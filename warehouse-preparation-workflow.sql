begin;
alter table public.warehouse_batches add column if not exists preparer_id uuid, add column if not exists preparer_name text, add column if not exists preparation_started_at timestamptz, add column if not exists sent_at timestamptz;
create table public.warehouse_notifications(id uuid primary key default gen_random_uuid(),recipient_id uuid not null,batch_id uuid references public.warehouse_batches(id) on delete set null,message text not null,created_at timestamptz not null default now(),read_at timestamptz);
alter table public.warehouse_notifications enable row level security;
revoke all on public.warehouse_notifications from anon,authenticated;
grant select on public.warehouse_notifications to authenticated; grant update(read_at) on public.warehouse_notifications to authenticated;
create policy wh_notifications_read on public.warehouse_notifications for select to authenticated using(recipient_id=auth.uid() and exists(select 1 from public.studio_members m where m.user_id=auth.uid() and m.active and m.warehouse_deleted_at is null));
create policy wh_notifications_update on public.warehouse_notifications for update to authenticated using(recipient_id=auth.uid() and exists(select 1 from public.studio_members m where m.user_id=auth.uid() and m.active and m.warehouse_deleted_at is null)) with check(recipient_id=auth.uid());
create index wh_notifications_recipient_idx on public.warehouse_notifications(recipient_id,created_at desc);
create table public.warehouse_order_days(branch text primary key, weekdays int[] not null check(weekdays <@ array[0,1,2,3,4,5,6]));
alter table public.warehouse_order_days enable row level security;revoke all on public.warehouse_order_days from anon,authenticated;grant select,insert,update on public.warehouse_order_days to authenticated;
create policy wh_days_read on public.warehouse_order_days for select to authenticated using(exists(select 1 from public.studio_members m where m.user_id=auth.uid() and m.active));
create policy wh_days_insert on public.warehouse_order_days for insert to authenticated with check(exists(select 1 from public.studio_members m where m.user_id=auth.uid() and m.active and m.role in ('admin','super_admin')));
create policy wh_days_update on public.warehouse_order_days for update to authenticated using(exists(select 1 from public.studio_members m where m.user_id=auth.uid() and m.active and m.role in ('admin','super_admin'))) with check(exists(select 1 from public.studio_members m where m.user_id=auth.uid() and m.active and m.role in ('admin','super_admin')));
insert into public.warehouse_order_days(branch,weekdays) values('Tüm marketler',array[0,1,2,3,4,5,6]);
create table public.warehouse_addition_requests(id uuid primary key default gen_random_uuid(),batch_id uuid not null references public.warehouse_batches(id),requester_id uuid not null,product_id uuid not null,product_name text not null,qty int not null check(qty>0),unit text not null check(unit in ('Adet','Koli','Palet')),status text not null default 'pending' check(status in ('pending','approved','rejected')),created_at timestamptz not null default now(),decided_at timestamptz,decided_by uuid);
alter table public.warehouse_addition_requests enable row level security;revoke all on public.warehouse_addition_requests from anon,authenticated;grant select on public.warehouse_addition_requests to authenticated;
create policy wh_additions_read on public.warehouse_addition_requests for select to authenticated using(exists(select 1 from public.studio_members m where m.user_id=auth.uid() and m.active and m.warehouse_deleted_at is null and (requester_id=auth.uid() or m.role='super_admin' or private.warehouse_allowed('review_orders'))));
create index wh_additions_batch_idx on public.warehouse_addition_requests(batch_id,status);
create or replace function private.warehouse_claim_batch(p_id uuid,p_release boolean default false) returns jsonb language plpgsql security definer set search_path='' as $$
declare b public.warehouse_batches%rowtype; m public.studio_members%rowtype;
begin
if not private.warehouse_allowed('review_orders') then raise exception 'Hazırlama yetkiniz yok';end if;
select * into m from public.studio_members where user_id=auth.uid();
select * into b from public.warehouse_batches where id=p_id for update;if not found or b.status<>'new' then raise exception 'Sipariş artık hazırlamaya açık değil';end if;
if p_release then if b.preparer_id is distinct from auth.uid() and m.role<>'super_admin' then raise exception 'Bu siparişi yalnızca hazırlayan veya Super Admin bırakabilir';end if;update public.warehouse_batches set preparer_id=null,preparer_name=null,preparation_started_at=null where id=p_id;return jsonb_build_object('ok',true);end if;
if b.preparer_id is not null and b.preparer_id<>auth.uid() then return jsonb_build_object('ok',false,'name',b.preparer_name);end if;
if b.preparer_id is null then update public.warehouse_batches set preparer_id=auth.uid(),preparer_name=coalesce(m.username,m.user_id::text),preparation_started_at=now() where id=p_id;insert into public.warehouse_notifications(recipient_id,batch_id,message) select x.user_id,p_id,coalesce(m.username,'Depocu')||' · '||b.buyer_name||' siparişini hazırlamaya başladı.' from public.studio_members x where x.active and x.user_id<>auth.uid() and x.role='warehouse_manager';end if;
return jsonb_build_object('ok',true,'name',coalesce(m.username,m.user_id::text));end $$;
create or replace function public.warehouse_claim_batch(p_id uuid,p_release boolean default false) returns jsonb language sql security invoker set search_path='' as $$select private.warehouse_claim_batch(p_id,p_release)$$;
create or replace function private.warehouse_request_addition(p_batch uuid,p_product uuid,p_qty int,p_unit text) returns uuid language plpgsql security definer set search_path='' as $$
declare b public.warehouse_batches%rowtype; p public.warehouse_products%rowtype; v uuid;
begin
if not private.warehouse_allowed('place_orders') then raise exception 'Sipariş yetkiniz yok';end if;
select * into b from public.warehouse_batches where id=p_batch for update;
if not found or b.status<>'new' or b.sent_at is not null or (b.buyer_id<>auth.uid() and not exists(select 1 from public.studio_members where user_id=auth.uid() and role='super_admin' and active)) then raise exception 'Bu siparişe ek ürün talebi oluşturulamaz';end if;
select * into p from public.warehouse_products where id=p_product and archived_at is null;if not found or p_qty is null or p_qty<1 or p_unit not in ('Adet','Koli','Palet') then raise exception 'Geçersiz ürün veya miktar';end if;
insert into public.warehouse_addition_requests(batch_id,requester_id,product_id,product_name,qty,unit) values(p_batch,auth.uid(),p_product,p.name,p_qty,p_unit) returning id into v;
insert into public.warehouse_notifications(recipient_id,batch_id,message) select user_id,p_batch,b.buyer_name||' için ek ürün onayı bekliyor: '||p.name from public.studio_members where active and role='super_admin';return v;end $$;
create or replace function public.warehouse_request_addition(p_batch uuid,p_product uuid,p_qty int,p_unit text) returns uuid language sql security invoker set search_path='' as $$select private.warehouse_request_addition(p_batch,p_product,p_qty,p_unit)$$;
create or replace function private.warehouse_decide_addition(p_id uuid,p_approve boolean) returns text language plpgsql security definer set search_path='' as $$
declare a public.warehouse_addition_requests%rowtype;b public.warehouse_batches%rowtype;p public.warehouse_products%rowtype;n bigint;result text;
begin
if not exists(select 1 from public.studio_members m where m.user_id=auth.uid() and m.active and m.role='super_admin') then raise exception 'Yalnızca Super Admin onaylayabilir';end if;
select * into a from public.warehouse_addition_requests where id=p_id;if not found then raise exception 'Talep bulunamadı';end if;
select * into b from public.warehouse_batches where id=a.batch_id for update;
select * into a from public.warehouse_addition_requests where id=p_id for update;if a.status<>'pending' then raise exception 'Talep zaten işlendi';end if;
if p_approve then if b.status<>'new' or b.sent_at is not null then raise exception 'Sipariş artık eklemeye açık değil';end if;
select * into p from public.warehouse_products where id=a.product_id and archived_at is null for update;if not found or (p.expiry_date is not null and p.expiry_date < (now() at time zone 'Europe/Amsterdam')::date) then raise exception 'Ürün siparişe kapalı';end if;
n=a.qty::bigint*case a.unit when 'Adet' then 1 when 'Koli' then p.units_per_case::bigint else p.units_per_case::bigint*p.cases_per_pallet end;if n>p.stock or n>2147483647 then raise exception 'Yetersiz stok';end if;
update public.warehouse_products set stock=stock-n::integer where id=p.id;
insert into public.warehouse_batch_lines(batch_id,product_id,product_name,qty,unit,units_per_case,cases_per_pallet,requested_units) values(b.id,p.id,p.name,a.qty,a.unit,p.units_per_case,p.cases_per_pallet,n);
result='approved';else result='rejected';end if;
update public.warehouse_addition_requests set status=result,decided_at=now(),decided_by=auth.uid() where id=p_id;
insert into public.warehouse_notifications(recipient_id,batch_id,message) values(a.requester_id,b.id,case when p_approve then 'Ek ürün onaylandı: ' else 'Ek ürün reddedildi: ' end||a.product_name);
if p_approve and b.preparer_id is not null and b.preparer_id<>a.requester_id then insert into public.warehouse_notifications(recipient_id,batch_id,message) values(b.preparer_id,b.id,'Siparişe yeni ürün eklendi: '||a.product_name||'. Kontrol listesini yeniden açın.');end if;return result;end $$;
create or replace function public.warehouse_decide_addition(p_id uuid,p_approve boolean) returns text language sql security invoker set search_path='' as $$select private.warehouse_decide_addition(p_id,p_approve)$$;
create or replace function private.warehouse_submit_dated_batch(p_id uuid,p_lines jsonb,p_note text,p_order_date date) returns uuid language plpgsql security definer set search_path='' as $$
declare v uuid; br text; days int[];begin
if p_order_date is null or not isfinite(p_order_date) or p_order_date<(now() at time zone 'Europe/Amsterdam')::date then raise exception 'Geçerli sipariş tarihi seçin';end if;
select warehouse_branch into br from public.studio_members where user_id=auth.uid() and active;
select weekdays into days from public.warehouse_order_days where branch=coalesce(br,'Tüm marketler');if not found then select weekdays into days from public.warehouse_order_days where branch='Tüm marketler';end if;
if days is not null and not (extract(dow from p_order_date)::int=any(days)) then raise exception 'Admin bu günü siparişe açmadı';end if;
v:=public.warehouse_submit_batch(p_id,p_lines,p_note);update public.warehouse_batches b set order_date=p_order_date,buyer_name=coalesce(nullif(br,''),b.buyer_name) where b.id=v and b.buyer_id=auth.uid() and b.status='new';return v;end $$;
create or replace function private.warehouse_review_with_proofs(p_id uuid,p_lines jsonb,p_approved boolean,p_paths text[]) returns text language plpgsql security definer set search_path='' as $$
declare result text;b public.warehouse_batches%rowtype;begin
if not private.warehouse_allowed('review_orders') then raise exception 'Depo yetkiniz yok';end if;
select * into b from public.warehouse_batches where id=p_id for update;
if not found or b.preparer_id is distinct from auth.uid() then raise exception 'Siparişi önce üzerinize alın';end if;
if exists(select 1 from public.warehouse_addition_requests where batch_id=p_id and status='pending') then raise exception 'Bekleyen ek ürün onayı var';end if;
if p_paths is null or cardinality(p_paths)<1 or cardinality(p_paths)>5 or (select count(distinct x) from unnest(p_paths) as x)<>cardinality(p_paths) then raise exception '1 ile 5 arasında farklı fotoğraf zorunludur';end if;
if exists(select 1 from unnest(p_paths) as x where split_part(x,'/',1)<>p_id::text or not exists(select 1 from storage.objects o where o.bucket_id='warehouse-order-proofs' and o.name=x)) then raise exception 'Sipariş fotoğrafları yüklenmedi veya geçersiz';end if;
result:=public.warehouse_review_batch(p_id,p_lines,p_approved);
update public.warehouse_batches set proof_paths=p_paths,sent_at=now() where id=p_id;
insert into public.warehouse_notifications(recipient_id,batch_id,message) values(b.buyer_id,b.id,case when result='waiting' then 'Siparişiniz kısmen hazırlandı; bekleyen ürün var.' else 'Siparişiniz hazırlandı ve gönderildi.' end||' Hazırlayan: '||coalesce(b.preparer_name,'Depocu'));return result;end $$;
revoke all on function private.warehouse_claim_batch(uuid,boolean),public.warehouse_claim_batch(uuid,boolean),private.warehouse_request_addition(uuid,uuid,int,text),public.warehouse_request_addition(uuid,uuid,int,text),private.warehouse_decide_addition(uuid,boolean),public.warehouse_decide_addition(uuid,boolean) from public,anon;
grant execute on function private.warehouse_claim_batch(uuid,boolean),public.warehouse_claim_batch(uuid,boolean),private.warehouse_request_addition(uuid,uuid,int,text),public.warehouse_request_addition(uuid,uuid,int,text),private.warehouse_decide_addition(uuid,boolean),public.warehouse_decide_addition(uuid,boolean) to authenticated;
commit;