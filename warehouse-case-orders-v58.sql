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
if p_id is null or jsonb_typeof(p_lines) is distinct from 'array' or jsonb_array_length(p_lines) not between 1 and 100 or length(coalesce(p_note,''))>2000 then raise exception 'Geçersiz sipariş';end if;
perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(p_id::text,0));
if exists(select 1 from public.warehouse_batches where id=p_id and buyer_id=auth.uid()) then return p_id;end if;
insert into public.warehouse_batches(id,buyer_id,buyer_name,note) values(p_id,auth.uid(),m,coalesce(p_note,''));
for l in select value from jsonb_array_elements(p_lines) order by value->>'product_id' loop
q=(l->>'qty')::integer;u=l->>'unit';
if q is null or q<1 or u is null or u not in ('Adet','Koli','Palet') then raise exception 'Geçersiz miktar';end if;
select * into pr from public.warehouse_products where id=(l->>'product_id')::uuid and archived_at is null for update;
if not found then raise exception 'Ürün bulunamadı';end if;
if pr.mixed_packaging then
  if u='Palet' then raise exception 'Farklı palet yapıları var. Koli veya adet olarak sipariş edin: %',pr.name; end if;
  if u='Koli' and not (case when jsonb_typeof(pr.packaging_options)='array' then jsonb_array_length(pr.packaging_options)>0 and not exists(select 1 from jsonb_array_elements(pr.packaging_options) x where x->>'pack' is distinct from pr.units_per_case::text) else false end) then raise exception 'Farklı koli yapıları var. Bu ürünü adet olarak sipariş edin: %',pr.name;end if;
end if;
-- Lot and legacy expiry availability is enforced atomically by the stock update trigger.
n=q::bigint*case u when 'Adet' then 1 when 'Koli' then pr.units_per_case::bigint else pr.units_per_case::bigint*pr.cases_per_pallet end;
if n>pr.stock or n>2147483647 then raise exception 'Yetersiz stok: %',pr.name;end if;
update public.warehouse_products set stock=stock-n::integer where id=pr.id;
insert into public.warehouse_batch_lines(batch_id,product_id,product_name,qty,unit,units_per_case,cases_per_pallet,requested_units) values(p_id,pr.id,pr.name,q,u,pr.units_per_case,pr.cases_per_pallet,n);
end loop;return p_id;end $function$
