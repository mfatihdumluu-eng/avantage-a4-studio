create or replace function private.wh_guard_expiry_edit() returns trigger language plpgsql set search_path to '' as $$
begin
if current_user in ('authenticated','anon') and new.expiry_date is distinct from old.expiry_date then
  raise exception 'SKT düzeltmesi yalnız Super Admin tarafından parti detayından yapılabilir';
end if;
return new;
end $$;
drop trigger if exists wh_guard_expiry_edit on public.warehouse_products;
create trigger wh_guard_expiry_edit before update of expiry_date on public.warehouse_products for each row execute function private.wh_guard_expiry_edit();
create or replace function private.wh_correct_expiry(p_product uuid,p_lot uuid,p_expected date,p_new date) returns jsonb language plpgsql security definer set search_path to '' as $$
declare pr public.warehouse_products%rowtype; lot public.warehouse_lots%rowtype; tracked bigint;
begin
if auth.uid() is null or not exists(select 1 from public.studio_members where user_id=auth.uid() and role='super_admin' and active and warehouse_deleted_at is null) then raise exception 'SKT düzeltme yetkisi yalnız Super Admin hesabındadır';end if;
if p_new is null or not isfinite(p_new) or p_new<date '1900-01-01' or p_new>date '9999-12-31' then raise exception 'Geçerli SKT girin';end if;
select * into pr from public.warehouse_products where id=p_product and archived_at is null for update;if not found then raise exception 'Ürün bulunamadı';end if;
select coalesce(sum(remaining_units),0) into tracked from public.warehouse_lots where product_id=p_product;
if p_lot is null then
if pr.stock<=tracked then raise exception 'Bu ürünün partili stoğu var. Doğru partiyi seçin.';end if;
if pr.expiry_date is distinct from p_expected then raise exception 'SKT değişti. Listeyi yenileyin.';end if;
update public.warehouse_products set expiry_date=p_new where id=p_product;
else
select * into lot from public.warehouse_lots where id=p_lot and product_id=p_product and remaining_units>0 for update;if not found then raise exception 'Aktif parti bulunamadı';end if;
if lot.expiry_date is distinct from p_expected then raise exception 'SKT değişti. Listeyi yenileyin.';end if;
update public.warehouse_lots set expiry_date=p_new where id=p_lot;
if pr.stock=tracked then update public.warehouse_products set expiry_date=(select min(expiry_date) from public.warehouse_lots where product_id=p_product and remaining_units>0) where id=p_product;end if;
end if;
return jsonb_build_object('stock',pr.stock,'old_expiry',p_expected,'new_expiry',p_new);
end $$;
revoke all on function private.wh_correct_expiry(uuid,uuid,date,date) from public,anon;
grant execute on function private.wh_correct_expiry(uuid,uuid,date,date) to authenticated;
create or replace function public.wh_correct_expiry(p_product uuid,p_lot uuid,p_expected date,p_new date) returns jsonb language sql set search_path to '' as $$ select private.wh_correct_expiry(p_product,p_lot,p_expected,p_new) $$;
revoke all on function public.wh_correct_expiry(uuid,uuid,date,date) from public,anon;
grant execute on function public.wh_correct_expiry(uuid,uuid,date,date) to authenticated;
CREATE OR REPLACE FUNCTION private.wh_count(p_action text, p_data jsonb)
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare u uuid:=auth.uid(); boss boolean; who text; enabled_now boolean; p public.warehouse_products%rowtype; c private.wh_counts%rowtype; v text; k uuid:=(p_data->>'id')::uuid; n int; staff jsonb; v_scan_barcode text; pname text; pk int; pl int; matches jsonb; proposed_date date; expiry_input text; breakdown jsonb; rack uuid; rack_code text; proposed_photo text; prev private.wh_counts%rowtype; entered_qty int; entered_rows jsonb; merge_from uuid; decision_mode text; combined_total bigint; merge_possible boolean; packaging jsonb; options jsonb; old_lots jsonb; legacy_qty bigint; append_row jsonb;
begin
select role='super_admin',username into boss,who from public.studio_members where user_id=u and active and warehouse_deleted_at is null and role in ('super_admin','warehouse_manager') for share;
if not found then raise exception 'Sayım yetkiniz yok';end if;
if p_action='access' and boss then
perform 1 from public.studio_members where user_id=k and role='warehouse_manager' and active and warehouse_deleted_at is null for update;
if not found then raise exception 'Depocu bulunamadı';end if;
insert into private.wh_count_access values(k,(p_data->>'enabled')::boolean) on conflict(id) do update set enabled=excluded.enabled;return 'true';
end if;
select coalesce((select enabled from private.wh_count_access where id=u),true) or boss into enabled_now;
if not enabled_now then raise exception 'Sayım yetkiniz kapalı';end if;
if p_action in ('submit','submit_new') then
  if k is null then raise exception 'Sayım kayıt kimliği zorunlu'; end if;
  perform pg_advisory_xact_lock(hashtextextended(k::text,42));
  select * into c from private.wh_counts where id=k;
  if found then
    if c.author<>u then raise exception 'Geçersiz sayım kimliği';end if;
    if c.state='approved' then return jsonb_build_object('state','approved','counted',c.counted,'id',c.id);end if;
    raise exception 'Bu kayıt daha önce gönderildi; sayım geçmişini kontrol edin.';
  end if;
end if;
if p_action in ('submit','submit_new') then
expiry_input:=trim(coalesce(p_data->>'expiry',''));
if expiry_input !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$' then raise exception 'Son kullanma tarihini (SKT/TETT) girin';end if;
begin proposed_date:=expiry_input::date;exception when others then raise exception 'Geçerli bir son kullanma tarihi girin';end;
if not isfinite(proposed_date) or proposed_date<date '1900-01-01' or proposed_date>date '9999-12-31' then raise exception 'Geçerli bir son kullanma tarihi girin';end if;
end if;
if p_action in ('submit','submit_new') then
proposed_photo:=nullif(p_data->>'photo_path','');if proposed_photo is not null and (not private.warehouse_allowed('catalog') or not exists(select 1 from storage.objects o where o.bucket_id='warehouse-product-images' and o.name=proposed_photo and o.owner_id=u::text and o.name like 'counts/%')) then raise exception 'Sayım fotoğrafı geçersiz veya yetkiniz yok';end if;
breakdown:=private.wh_count_date_rows(p_data,proposed_date);
select min((x->>'expiry')::date) into proposed_date from jsonb_array_elements(breakdown) x;
rack:=nullif(p_data->>'rack','')::uuid;
if rack is not null then select wr.code into rack_code from private.wh_racks wr where wr.id=rack and wr.active;if not found then raise exception 'Raf bulunamadı';end if;end if;
end if;
if p_action='lookup' then
v_scan_barcode:=trim(coalesce(p_data->>'barcode',''));
if length(v_scan_barcode) not between 1 and 64 then raise exception 'Geçersiz barkod';end if;
select coalesce(jsonb_agg(jsonb_build_object('id',pr.id,'name',pr.name,'barcode',pr.barcode,'case_barcode',pr.case_barcode,'stock',pr.stock,'units_per_case',pr.units_per_case,'cases_per_pallet',pr.cases_per_pallet)),'[]') into matches from public.warehouse_products pr where pr.archived_at is null and (private.wh_barcode_key(pr.barcode)=private.wh_barcode_key(v_scan_barcode) or private.wh_barcode_key(pr.case_barcode)=private.wh_barcode_key(v_scan_barcode) or exists(select 1 from private.wh_product_scan_codes bc where bc.product_id=pr.id and bc.code_key=private.wh_barcode_key(v_scan_barcode)));
return jsonb_build_object('matches',matches,'pending',exists(select 1 from private.wh_counts where state='pending' and version='new' and private.wh_barcode_key(proposed_barcode)=private.wh_barcode_key(v_scan_barcode)));
end if;
if p_action='submit_new' then
v_scan_barcode:=trim(coalesce(p_data->>'barcode',''));pname:=trim(coalesce(p_data->>'name',''));pk:=(p_data->>'pack')::int;pl:=(p_data->>'pallet')::int;n:=(p_data->>'qty')::int;
if k is null or length(v_scan_barcode) not between 1 and 64 or length(pname) not between 1 and 200 or pk is null or pk<1 or pl is null or pl<1 or n is null or n<0 then raise exception 'Ürün ve miktar bilgilerini kontrol edin';end if;
perform pg_advisory_xact_lock(hashtextextended(private.wh_barcode_key(v_scan_barcode),0));
if exists(select 1 from public.warehouse_products pr where pr.archived_at is null and (private.wh_barcode_key(pr.barcode)=private.wh_barcode_key(v_scan_barcode) or private.wh_barcode_key(pr.case_barcode)=private.wh_barcode_key(v_scan_barcode) or exists(select 1 from private.wh_product_scan_codes bc where bc.product_id=pr.id and bc.code_key=private.wh_barcode_key(v_scan_barcode)))) then raise exception 'Barkod kayıtlı. Yeniden okutun.';end if;
if exists(select 1 from private.wh_counts where state='pending' and version='new' and private.wh_barcode_key(proposed_barcode)=private.wh_barcode_key(v_scan_barcode)) then raise exception 'Bu barkod için onay bekleniyor';end if;
insert into private.wh_counts(id,author,worker,product,title,initial,counted,version,note,proposed_name,proposed_barcode,proposed_pack,proposed_pallet,proposed_expiry,expiry_breakdown,rack_id,proposed_photo,entered_count,entered_breakdown,save_mode) values(k,u,who,gen_random_uuid(),pname,0,n,'new',left(p_data->>'note',500),pname,v_scan_barcode,pk,pl,proposed_date,breakdown,rack,proposed_photo,n,breakdown,'direct') returning * into c;
insert into public.warehouse_products(id,name,barcode,stock,units_per_case,cases_per_pallet,expiry_date) values(c.product,c.proposed_name,c.proposed_barcode,c.counted,c.proposed_pack,c.proposed_pallet,c.proposed_expiry);
packaging:=private.wh_count_packaging(p_data,pk,pl,breakdown); update private.wh_counts set packaging_breakdown=packaging where id=k; select coalesce(jsonb_agg(z),'[]') into options from (select distinct (x->>'pack')::int as pack,(x->>'pallet')::int as pallet from jsonb_array_elements(packaging) x where (x->>'qty')::int>0) z; update public.warehouse_products set packaging_options=options,mixed_packaging=jsonb_array_length(options)>1 where id=c.product; if c.expiry_breakdown is not null then perform private.wh_reconcile_count(c.product,c.id,c.expiry_breakdown,c.counted);end if;
if c.proposed_photo is not null then update public.warehouse_products set photo_path=c.proposed_photo,photo_url=null where id=c.product;end if;
if c.rack_id is not null then update public.warehouse_products set warehouse_location=(select wr.code from private.wh_racks wr where wr.id=c.rack_id) where id=c.product;end if;
update private.wh_counts set state='approved',decided=now(),reviewer=u where id=k;return jsonb_build_object('state','approved','counted',c.counted,'id',k);
end if;
if p_action='history' then
return (
with eligible as (
 select hc.id,hc.product,hc.title,hc.worker,hc.created,hc.decided,hc.initial,hc.counted,coalesce(hc.entered_count,hc.counted) entered_count,hc.save_mode,hc.proposed_pack,hc.proposed_pallet,hc.proposed_expiry,hc.note,hc.expiry_breakdown,hc.entered_breakdown,hc.packaging_breakdown,coalesce(hc.proposed_barcode,hp.barcode) barcode,wr.code rack,coalesce(hp.stock,0) current_stock,coalesce(hp.name,hc.title) product_name
 from private.wh_counts hc left join public.warehouse_products hp on hp.id=hc.product left join private.wh_racks wr on wr.id=hc.rack_id
 where hc.state='approved' and hc.created >= now()-interval '1 year' and (boss or hc.author=u) and (nullif(p_data->>'product','') is null or hc.product=(p_data->>'product')::uuid)
), ranked as (
 select e.*,count(*) over(partition by product) history_count,row_number() over(partition by product order by created desc,id desc) rn
 from eligible e
), filtered as (
 select * from ranked where (nullif(p_data->>'product','') is not null or rn=1) and (coalesce(p_data->>'q','')='' or position(lower(p_data->>'q') in lower(concat_ws(' ',product_name,title,barcode,worker)))>0)
), page as (
 select * from filtered order by (case when nullif(p_data->>'product','') is null and current_stock>0 then 0 else 1 end),created desc,id desc
 limit 100 offset greatest(0,coalesce((p_data->>'offset')::int,0))
)
select jsonb_build_object('total',(select count(*) from filtered),'rows',coalesce((select jsonb_agg(to_jsonb(page) order by (case when nullif(p_data->>'product','') is null and current_stock>0 then 0 else 1 end),created desc,id desc) from page),'[]'::jsonb))
);
end if;
if p_action='list' then
if boss then select jsonb_agg(jsonb_build_object('id',m.user_id,'name',m.username,'enabled',coalesce(a.enabled,true))) into staff from public.studio_members m left join private.wh_count_access a on a.id=m.user_id where m.role='warehouse_manager' and m.active and m.warehouse_deleted_at is null;end if;
return jsonb_build_object('staff',staff,'rows',(select jsonb_agg(x) from (select * from private.wh_counts where (boss or author=u) and (state='pending' or created >= now()-interval '1 year') order by (state='pending') desc,created desc limit 500) x));end if;
if p_action in ('approve','reject') then
if not boss then raise exception 'Yalnız Super Admin karar verebilir';end if;
select * into c from private.wh_counts where id=k and state='pending' for update;
if not found then raise exception 'Sayım daha önce işlendi';end if;
if p_action='reject' then update private.wh_counts set state='rejected',decided=now(),reviewer=u where id=k;return 'true';end if;
if c.version='new' then
perform pg_advisory_xact_lock(hashtextextended(private.wh_barcode_key(c.proposed_barcode),0));
if exists(select 1 from public.warehouse_products pr where pr.archived_at is null and (private.wh_barcode_key(pr.barcode)=private.wh_barcode_key(c.proposed_barcode) or private.wh_barcode_key(pr.case_barcode)=private.wh_barcode_key(c.proposed_barcode) or exists(select 1 from private.wh_product_scan_codes bc where bc.product_id=pr.id and bc.code_key=private.wh_barcode_key(c.proposed_barcode)))) then raise exception 'Barkod başka ürüne tanımlanmış. Sayımı reddedin ve tekrar okutun.';end if;
insert into public.warehouse_products(id,name,barcode,stock,units_per_case,cases_per_pallet,expiry_date) values(c.product,c.proposed_name,c.proposed_barcode,c.counted,c.proposed_pack,c.proposed_pallet,c.proposed_expiry);
if c.expiry_breakdown is not null then perform private.wh_reconcile_count(c.product,c.id,c.expiry_breakdown,c.counted);end if;
if c.proposed_photo is not null then update public.warehouse_products set photo_path=c.proposed_photo,photo_url=null where id=c.product;end if;
if c.rack_id is not null then update public.warehouse_products set warehouse_location=(select wr.code from private.wh_racks wr where wr.id=c.rack_id) where id=c.product;end if;
update private.wh_counts set state='approved',decided=now(),reviewer=u where id=k;return 'true';
end if;
elsif p_action in ('read','submit') then c.product:=(p_data->>'product')::uuid;
else raise exception 'Geçersiz işlem';end if;
select * into p from public.warehouse_products where id=c.product and archived_at is null for update;
if not found then raise exception 'Ürün bulunamadı';end if;
select xmin::text into v from public.warehouse_products where id=p.id;
if p_action in ('read','submit') then
  select * into prev from private.wh_counts where product=p.id and state='approved' and decided >= ((now() at time zone 'Europe/Amsterdam')::date::timestamp at time zone 'Europe/Amsterdam') order by decided desc,created desc,id desc limit 1;
  merge_possible:=prev.id is not null and p.stock=prev.counted and prev.expiry_breakdown is not null and not exists(select 1 from jsonb_array_elements(prev.expiry_breakdown) ex where ex->>'expiry' is null) and coalesce((select jsonb_agg(jsonb_build_object('expiry',z.dt,'qty',z.qty) order by z.dt) from (select expiry_date dt,sum(remaining_units)::bigint qty from public.warehouse_lots where product_id=p.id and remaining_units>0 group by expiry_date) z),'[]'::jsonb)=coalesce((select jsonb_agg(x.value order by x.value->>'expiry') from jsonb_array_elements(prev.expiry_breakdown) x where (x.value->>'qty')::bigint>0),'[]'::jsonb);
end if;
if p_action='read' then return jsonb_build_object('version',v,'stock',p.stock,'pack',p.units_per_case,'pallet',p.cases_per_pallet,'pack_known',p.case_pack_confirmed,'pallet_known',p.pallet_pack_confirmed,'mixed_packaging',p.mixed_packaging,'packaging_options',p.packaging_options,'name',p.name,'barcode',p.barcode,'previous_count',case when prev.id is not null then jsonb_build_object('id',prev.id,'counted',prev.counted,'rack',prev.rack_id,'can_merge',merge_possible) else null end);end if;
if exists(select 1 from public.warehouse_batch_lines l join public.warehouse_batches b on b.id=l.batch_id where l.product_id=p.id and b.status='new' and not b.test_order) then raise exception 'Açık sipariş var. Sevkiyat sonrası yeniden sayın.';end if;
if p_action='submit' then
if v is distinct from p_data->>'version' then raise exception 'Ürün değişti. Yeniden seçip sayın.';end if;
n:=(p_data->>'qty')::int;
pname:=trim(coalesce(p_data->>'name',p.name));pk:=coalesce((p_data->>'pack')::int,p.units_per_case);pl:=coalesce((p_data->>'pallet')::int,p.cases_per_pallet);
if length(pname) not between 1 and 200 or pk<1 or pl<1 or n is null or n<0 then raise exception 'Ürün ve miktar bilgilerini kontrol edin';end if;
if exists(select 1 from private.wh_counts where product=p.id and state='pending') then raise exception 'Bu ürün için onay bekleyen sayım var';end if;
entered_qty:=n; entered_rows:=breakdown; decision_mode:='direct'; packaging:=private.wh_count_packaging(p_data,pk,pl,entered_rows);
if p_data->>'merge_mode'='append' then
  if entered_qty<=0 or p.stock::bigint+entered_qty>2147483647 then raise exception 'Yeni parti miktarı geçersiz';end if;
  select p.stock-coalesce(sum(l.remaining_units),0),coalesce(jsonb_agg(jsonb_build_object('expiry',l.expiry_date,'qty',l.remaining_units)),'[]') into legacy_qty,old_lots from public.warehouse_lots l where l.product_id=p.id and l.remaining_units>0;
  if legacy_qty<0 then raise exception 'Parti ve stok toplamları uyuşmuyor';end if;
  if legacy_qty>0 then old_lots:=old_lots||jsonb_build_array(jsonb_build_object('expiry',p.expiry_date,'qty',legacy_qty));end if;
  select jsonb_agg(jsonb_build_object('expiry',z.dt,'qty',z.qty) order by z.dt nulls last) into breakdown from (select (x.value->>'expiry')::date dt,sum((x.value->>'qty')::bigint) qty from jsonb_array_elements(old_lots||entered_rows) x group by 1) z;
  n:=p.stock+entered_qty;decision_mode:='append';
  select min((x->>'expiry')::date) into proposed_date from jsonb_array_elements(breakdown) x;
elsif prev.id is not null then
  if coalesce(p_data->>'merge_mode','') not in ('merge','replace') or (p_data->>'previous_id') is distinct from prev.id::text then raise exception 'Bu ürün bugün zaten sayıldı. Yeniden seçip birleştirme veya yeni toplam kararını verin.';end if;
  if p_data->>'merge_mode'='merge' then
    if not coalesce(merge_possible,false) then raise exception 'Önceki sayımdan sonra stok değişti; miktarlar birleştirilemez. Güncel toplamı yeniden sayın.';end if;
    select sum(z.qty),jsonb_agg(jsonb_build_object('expiry',z.dt,'qty',z.qty) order by z.dt) into combined_total,breakdown from (select (x.value->>'expiry')::date dt,sum((x.value->>'qty')::bigint) qty from jsonb_array_elements(prev.expiry_breakdown||entered_rows) x group by 1) z;
    if combined_total is null or combined_total>2147483647 or combined_total<>prev.counted::bigint+entered_qty then raise exception 'Birleştirilmiş sayım toplamı geçersiz';end if;
    n:=combined_total::int; merge_from:=prev.id; decision_mode:='merge';
    select min((x->>'expiry')::date) into proposed_date from jsonb_array_elements(breakdown) x;
  else decision_mode:='replace';end if;
elsif coalesce(p_data->>'merge_mode','')='merge' then raise exception 'Önceki sayım artık güncel değil. Ürünü tekrar seçin.';end if;
insert into private.wh_counts(id,author,worker,product,title,initial,counted,version,note,proposed_name,proposed_pack,proposed_pallet,proposed_expiry,expiry_breakdown,rack_id,proposed_photo,entered_count,entered_breakdown,merged_from,save_mode) values(k,u,who,p.id,p.name,p.stock,n,v,left(p_data->>'note',500),pname,pk,pl,proposed_date,breakdown,rack,proposed_photo,entered_qty,entered_rows,merge_from,decision_mode) returning * into c;
update private.wh_counts set packaging_breakdown=packaging where id=k;
if decision_mode='merge' then packaging:=coalesce(prev.packaging_breakdown,private.wh_count_packaging('{}'::jsonb,prev.proposed_pack,prev.proposed_pallet,prev.expiry_breakdown))||packaging;end if;
-- Preserve previous aggregate options for a merged count and for older clients that cannot report mixed packaging.
select coalesce(jsonb_agg(z),'[]') into options from (select distinct (x->>'pack')::int as pack,(x->>'pallet')::int as pallet from jsonb_array_elements(packaging) x where (x->>'qty')::int>0 union select distinct (x->>'pack')::int,(x->>'pallet')::int from jsonb_array_elements(coalesce(p.packaging_options,'[]')) x where decision_mode in ('merge','append') or (p.mixed_packaging and not (p_data?'packaging_rows')) union select p.units_per_case,p.cases_per_pallet where decision_mode='append' and p.stock>0 and coalesce(jsonb_array_length(p.packaging_options),0)=0) z;
end if;
if v<>c.version or p.stock<>c.initial then raise exception 'Stok veya ürün değişti. Sayımı reddedip yeniden sayın.';end if;
if decision_mode='append' then
for append_row in select value from jsonb_array_elements(entered_rows) where (value->>'qty')::int>0 loop
insert into public.warehouse_lots(product_id,lot_code,expiry_date,received_units,remaining_units,received_by,note) values(p.id,'SAYIM-'||left(c.id::text,12)||'-'||(append_row->>'expiry'),(append_row->>'expiry')::date,(append_row->>'qty')::int,(append_row->>'qty')::int,u,'Yeni parti girişi');
end loop;
update public.warehouse_products set stock=c.counted,name=coalesce(c.proposed_name,p.name),units_per_case=coalesce(c.proposed_pack,p.units_per_case),cases_per_pallet=coalesce(c.proposed_pallet,p.cases_per_pallet),expiry_date=case when legacy_qty>0 then p.expiry_date else proposed_date end,warehouse_location=case when rack_code is null then p.warehouse_location when coalesce(p.warehouse_location,'')='' then rack_code when rack_code=any(regexp_split_to_array(p.warehouse_location,',\\s*')) then p.warehouse_location else concat_ws(', ',p.warehouse_location,rack_code) end,photo_path=coalesce(c.proposed_photo,p.photo_path),photo_url=case when c.proposed_photo is not null then null else p.photo_url end where id=p.id;
elsif c.expiry_breakdown is not null then
perform private.wh_reconcile_count(p.id,c.id,c.expiry_breakdown,c.counted);
update public.warehouse_products set name=coalesce(c.proposed_name,p.name),units_per_case=coalesce(c.proposed_pack,p.units_per_case),cases_per_pallet=coalesce(c.proposed_pallet,p.cases_per_pallet),expiry_date=coalesce(c.proposed_expiry,p.expiry_date),warehouse_location=case when decision_mode='merge' and rack_code is not null then case when coalesce(p.warehouse_location,'')='' then rack_code when rack_code=any(regexp_split_to_array(p.warehouse_location,',\s*')) then p.warehouse_location else concat_ws(', ',p.warehouse_location,rack_code) end else coalesce((select wr.code from private.wh_racks wr where wr.id=c.rack_id),p.warehouse_location) end,photo_path=coalesce(c.proposed_photo,p.photo_path),photo_url=case when c.proposed_photo is not null then null else p.photo_url end where id=p.id;
elsif c.counted<>p.stock or coalesce(c.proposed_pack,p.units_per_case)<>p.units_per_case or coalesce(c.proposed_pallet,p.cases_per_pallet)<>p.cases_per_pallet or coalesce(c.proposed_name,p.name)<>p.name or (c.proposed_expiry is not null and c.proposed_expiry is distinct from p.expiry_date) then
update public.warehouse_products set stock=c.counted,name=coalesce(c.proposed_name,p.name),units_per_case=coalesce(c.proposed_pack,p.units_per_case),cases_per_pallet=coalesce(c.proposed_pallet,p.cases_per_pallet),expiry_date=coalesce(c.proposed_expiry,p.expiry_date) where id=p.id;
end if;
if p_action='submit' then update public.warehouse_products set packaging_options=options,mixed_packaging=jsonb_array_length(options)>1 where id=p.id;end if;
update private.wh_counts set state='approved',decided=now(),reviewer=u where id=k;if p_action='submit' then return jsonb_build_object('state','approved','counted',c.counted,'id',k);end if;return 'true';
end $function$
;