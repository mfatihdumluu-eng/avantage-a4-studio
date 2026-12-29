begin;
alter table public.studio_members add column if not exists warehouse_permissions jsonb;
alter table public.studio_members add constraint wh_permissions_object check(warehouse_permissions is null or jsonb_typeof(warehouse_permissions)='object');
create or replace function private.warehouse_allowed(p text) returns boolean language sql stable security definer set search_path='' as $$
select coalesce((select case when m.role='super_admin' then true when m.warehouse_permissions ? p then m.warehouse_permissions->p='true'::jsonb else
case p when 'catalog' then m.role='warehouse_manager' when 'bulk_import' then false when 'place_orders' then m.role in ('user','admin') when 'review_orders' then m.role='warehouse_manager' when 'view_all_orders' then m.role in ('warehouse_manager','admin') when 'send_messages' then m.role='user' when 'reply_messages' then m.role='warehouse_manager' else false end end
from public.studio_members m where m.user_id=auth.uid() and m.active and m.warehouse_deleted_at is null),false) $$;
revoke all on function private.warehouse_allowed(text) from public,anon;
grant execute on function private.warehouse_allowed(text) to authenticated;
alter policy wh_products_insert on public.warehouse_products with check (private.warehouse_allowed('catalog'));
alter policy wh_products_update on public.warehouse_products using (private.warehouse_allowed('catalog')) with check (private.warehouse_allowed('catalog'));
alter policy wh_batch_read on public.warehouse_batches using (exists(select 1 from public.studio_members m where m.user_id=auth.uid() and m.active and m.warehouse_deleted_at is null and (buyer_id=auth.uid() or private.warehouse_allowed('view_all_orders') or private.warehouse_allowed('review_orders'))));
alter policy wh_orders_read on public.warehouse_orders using (exists(select 1 from public.studio_members m where m.user_id=auth.uid() and m.active and m.warehouse_deleted_at is null and (buyer_id=auth.uid() or private.warehouse_allowed('view_all_orders') or private.warehouse_allowed('review_orders'))));
alter policy wh_questions_read on public.warehouse_questions using (private.warehouse_allowed('reply_messages') or (private.warehouse_allowed('send_messages') and sender_id=auth.uid()));
alter policy wh_questions_insert on public.warehouse_questions with check (private.warehouse_allowed('send_messages') and sender_id=auth.uid() and sender_name=(select coalesce(nullif(m.username,''),m.user_id::text) from public.studio_members m where m.user_id=auth.uid()));
alter policy wh_questions_answer on public.warehouse_questions using (private.warehouse_allowed('reply_messages')) with check (private.warehouse_allowed('reply_messages'));
alter policy wh_product_photo_insert on storage.objects with check (bucket_id='warehouse-product-images' and private.warehouse_allowed('catalog'));
alter policy wh_order_proof_insert on storage.objects with check (bucket_id='warehouse-order-proofs' and private.warehouse_allowed('review_orders') and exists(select 1 from public.warehouse_batches b where b.id::text=split_part(name,'/',1) and b.status='new'));
CREATE OR REPLACE FUNCTION public.warehouse_place_order(p_product uuid, p_quantity integer, p_request uuid)
 RETURNS uuid
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare v_name text; v_buyer text; v_existing public.warehouse_orders%rowtype;
begin
 if auth.uid() is null or p_quantity is null or p_quantity<1 or p_request is null then raise exception 'Geçersiz sipariş'; end if;
 select coalesce(nullif(username,''),user_id::text) into v_buyer from public.studio_members where user_id=auth.uid() and private.warehouse_allowed('place_orders');
 if not found then raise exception 'Sipariş yetkiniz yok'; end if;
 perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(p_request::text,0));
 select * into v_existing from public.warehouse_orders where id=p_request;
 if found then if v_existing.buyer_id=auth.uid() and v_existing.product_id=p_product and v_existing.quantity=p_quantity then return p_request; else raise exception 'Geçersiz istek'; end if; end if;
 update public.warehouse_products set stock=stock-p_quantity where id=p_product and stock>=p_quantity returning name into v_name;
 if not found then raise exception 'Yetersiz stok veya ürün bulunamadı'; end if;
 insert into public.warehouse_orders(id,product_id,product_name,quantity,buyer_id,buyer_name) values(p_request,p_product,v_name,p_quantity,auth.uid(),v_buyer);
 return p_request;
end $function$
;
CREATE OR REPLACE FUNCTION public.warehouse_review_batch(p_id uuid, p_lines jsonb, p_approved boolean)
 RETURNS text
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare b public.warehouse_batches%rowtype; r public.warehouse_batch_lines%rowtype; l jsonb; q integer; u text; mode text; note text; n bigint; delta bigint; waiting boolean:=false;
begin
if not private.warehouse_allowed('review_orders') then raise exception 'Depo yetkiniz yok';end if;
select * into b from public.warehouse_batches where id=p_id for update;if not found or b.status<>'new' then raise exception 'Sipariş daha önce işlendi veya bulunamadı';end if;
if jsonb_typeof(p_lines)<>'array' or jsonb_array_length(p_lines)<>(select count(*) from public.warehouse_batch_lines where batch_id=p_id) or (select count(distinct value->>'id') from jsonb_array_elements(p_lines))<>jsonb_array_length(p_lines) then raise exception 'Tüm ürünleri kontrol edin';end if;
for l in select value from jsonb_array_elements(p_lines) order by value->>'id' loop
select * into r from public.warehouse_batch_lines where id=(l->>'id')::uuid and batch_id=p_id;
if not found or coalesce((l->>'checked')::boolean,false)=false then raise exception 'Tüm ürünleri kontrol edin';end if;
q=(l->>'actual_qty')::integer;u=l->>'actual_unit';mode=l->>'mode';note=coalesce(l->>'note','');
if q is null or q<0 or u is null or u not in ('Adet','Koli','Palet') or mode is null or mode not in ('normal','waiting','none') or (mode<>'normal' and q<>0) then raise exception 'Geçersiz gönderim';end if;
n=q::bigint*case u when 'Adet' then 1 when 'Koli' then r.units_per_case::bigint else r.units_per_case::bigint*r.cases_per_pallet end;
if n>2147483647 then raise exception 'Miktar çok büyük';end if;
if (n<>r.requested_units or mode<>'normal') and (not coalesce(p_approved,false) or length(trim(note))=0 or length(note)>2000) then raise exception 'Fark açıklaması ve onay zorunlu';end if;
delta=n-r.requested_units;
if delta>0 then update public.warehouse_products set stock=stock-delta::integer where id=r.product_id and stock>=delta;if not found then raise exception 'Fazla gönderim için stok yetersiz';end if;end if;
-- Reserved missing stock is not automatically released because physical shortage may exist.
update public.warehouse_batch_lines set actual_qty=q,actual_unit=u,actual_units=n::integer,mode=l->>'mode',note=coalesce(l->>'note','') where id=r.id;
if mode='waiting' then waiting=true;end if;
end loop;
update public.warehouse_batches set status=case when waiting then 'waiting' else 'completed' end,reviewed_at=now(),reviewer_id=auth.uid() where id=p_id;return case when waiting then 'waiting' else 'completed' end;end $function$
;
CREATE OR REPLACE FUNCTION public.warehouse_submit_batch(p_id uuid, p_lines jsonb, p_note text)
 RETURNS uuid
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare m text; l jsonb; pr public.warehouse_products%rowtype; q integer; u text; n bigint;
begin
select coalesce(nullif(username,''),user_id::text) into m from public.studio_members where user_id=auth.uid() and private.warehouse_allowed('place_orders');
if not found then raise exception 'Sipariş yetkiniz yok';end if;
if p_id is null or jsonb_typeof(p_lines)<>'array' or jsonb_array_length(p_lines) not between 1 and 100 or length(coalesce(p_note,''))>2000 then raise exception 'Geçersiz sipariş';end if;
perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(p_id::text,0));
if exists(select 1 from public.warehouse_batches where id=p_id and buyer_id=auth.uid()) then return p_id;end if;
insert into public.warehouse_batches(id,buyer_id,buyer_name,note) values(p_id,auth.uid(),m,coalesce(p_note,''));
for l in select value from jsonb_array_elements(p_lines) order by value->>'product_id' loop
q=(l->>'qty')::integer;u=l->>'unit';
if q is null or q<1 or u is null or u not in ('Adet','Koli','Palet') then raise exception 'Geçersiz miktar';end if;
select * into pr from public.warehouse_products where id=(l->>'product_id')::uuid for update;
if not found then raise exception 'Ürün bulunamadı';end if;
if pr.expiry_date is not null and pr.expiry_date < (now() at time zone 'Europe/Amsterdam')::date then raise exception 'Tarihi geçmiş ürün sipariş edilemez: %',pr.name;end if;
n=q::bigint*case u when 'Adet' then 1 when 'Koli' then pr.units_per_case::bigint else pr.units_per_case::bigint*pr.cases_per_pallet end;
if n>pr.stock or n>2147483647 then raise exception 'Yetersiz stok: %',pr.name;end if;
update public.warehouse_products set stock=stock-n::integer where id=pr.id;
insert into public.warehouse_batch_lines(batch_id,product_id,product_name,qty,unit,units_per_case,cases_per_pallet,requested_units) values(p_id,pr.id,pr.name,q,u,pr.units_per_case,pr.cases_per_pallet,n);
end loop;return p_id;end $function$
;
CREATE OR REPLACE FUNCTION private.warehouse_review_with_proofs(p_id uuid, p_lines jsonb, p_approved boolean, p_paths text[])
 RETURNS text
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare result text;
begin
if not private.warehouse_allowed('review_orders') then raise exception 'Depo yetkiniz yok'; end if;
if p_paths is null or cardinality(p_paths)<1 or cardinality(p_paths)>5 or (select count(distinct x) from unnest(p_paths) as x)<>cardinality(p_paths) then raise exception '1 ile 5 arasında farklı fotoğraf zorunludur'; end if;
if exists(select 1 from unnest(p_paths) as x where split_part(x,'/',1)<>p_id::text or not exists(select 1 from storage.objects o where o.bucket_id='warehouse-order-proofs' and o.name=x)) then raise exception 'Sipariş fotoğrafları yüklenmedi veya geçersiz'; end if;
result:=public.warehouse_review_batch(p_id,p_lines,p_approved);
update public.warehouse_batches set proof_paths=p_paths where id=p_id;
return result;
end $function$
;
create or replace function private.warehouse_bulk_import(p_rows jsonb) returns jsonb language plpgsql security definer set search_path='' as $$
declare r record; inserted int:=0; skipped int:=0; n int;
begin
if not private.warehouse_allowed('bulk_import') then raise exception 'Toplu ürün yükleme yetkiniz yok';end if;
if jsonb_typeof(p_rows) is distinct from 'array' or jsonb_array_length(p_rows) not between 1 and 1000 then raise exception '1–1000 ürün gerekli';end if;
lock table public.warehouse_products in share row exclusive mode;
for r in select * from jsonb_to_recordset(p_rows) as x(name text,sku text,barcode text,category text,size text,brand text,stock integer,units_per_case integer,cases_per_pallet integer,min_stock integer,case_barcode text,warehouse_location text,photo_url text,description text) loop
if nullif(trim(r.name),'') is null or nullif(trim(r.category),'') is null or nullif(trim(r.size),'') is null or length(r.name)>200 or length(r.category)>100 or length(r.size)>80 or r.stock is null or r.stock<0 or coalesce(r.units_per_case,1)<1 or coalesce(r.cases_per_pallet,1)<1 or coalesce(r.min_stock,0)<0 or (coalesce(r.photo_url,'')<>'' and r.photo_url !~* '^https://') then raise exception 'Geçersiz ürün: %',r.name; end if;
if exists(select 1 from public.warehouse_products p where lower(trim(p.name))=lower(trim(r.name)) or (nullif(trim(r.sku),'') is not null and lower(p.sku)=lower(trim(r.sku))) or (nullif(trim(r.barcode),'') is not null and p.barcode=trim(r.barcode))) then skipped:=skipped+1;continue;end if;
insert into public.warehouse_products(name,sku,barcode,category,size,brand,stock,units_per_case,cases_per_pallet,min_stock,case_barcode,warehouse_location,photo_url,description)
values(trim(r.name),nullif(trim(r.sku),''),coalesce(trim(r.barcode),''),trim(r.category),trim(r.size),coalesce(trim(r.brand),''),r.stock,coalesce(r.units_per_case,1),coalesce(r.cases_per_pallet,1),coalesce(r.min_stock,0),coalesce(r.case_barcode,''),coalesce(r.warehouse_location,''),coalesce(r.photo_url,''),coalesce(r.description,'')) on conflict do nothing;
get diagnostics n=row_count;inserted:=inserted+n;skipped:=skipped+1-n;
end loop;
return jsonb_build_object('inserted',inserted,'skipped',skipped);
end $$;
revoke all on function private.warehouse_bulk_import(jsonb) from public,anon;grant execute on function private.warehouse_bulk_import(jsonb) to authenticated;
create or replace function public.warehouse_bulk_import(p_rows jsonb) returns jsonb language sql security invoker set search_path='' as $$select private.warehouse_bulk_import(p_rows)$$;
revoke all on function public.warehouse_bulk_import(jsonb) from public,anon;grant execute on function public.warehouse_bulk_import(jsonb) to authenticated;
commit;