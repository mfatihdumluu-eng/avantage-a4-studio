begin;
alter table public.warehouse_products add column if not exists archived_at timestamptz, add column if not exists photo_path text;
alter table public.warehouse_batches add column if not exists proof_paths text[] not null default array[]::text[];
alter table public.warehouse_batches add constraint wh_proof_max_5 check(cardinality(proof_paths)<=5);
insert into storage.buckets(id,name,public,file_size_limit,allowed_mime_types) values
('warehouse-product-images','warehouse-product-images',false,10485760,array['image/jpeg','image/png','image/webp']),
('warehouse-order-proofs','warehouse-order-proofs',false,10485760,array['image/jpeg','image/png','image/webp']);
create policy wh_product_photo_read on storage.objects for select to authenticated using (bucket_id='warehouse-product-images' and exists(select 1 from public.studio_members m where m.user_id=auth.uid() and m.active and m.role in ('user','admin','super_admin','warehouse_manager')));
create policy wh_product_photo_insert on storage.objects for insert to authenticated with check (bucket_id='warehouse-product-images' and exists(select 1 from public.studio_members m where m.user_id=auth.uid() and m.active and m.role in ('super_admin','warehouse_manager')));
create policy wh_order_proof_read on storage.objects for select to authenticated using (bucket_id='warehouse-order-proofs' and exists(select 1 from public.warehouse_batches b where b.id::text=split_part(name,'/',1)));
create policy wh_order_proof_insert on storage.objects for insert to authenticated with check (bucket_id='warehouse-order-proofs' and exists(select 1 from public.studio_members m where m.user_id=auth.uid() and m.active and m.role in ('super_admin','warehouse_manager')) and exists(select 1 from public.warehouse_batches b where b.id::text=split_part(name,'/',1) and b.status='new'));
create or replace function private.warehouse_review_with_proofs(p_id uuid,p_lines jsonb,p_approved boolean,p_paths text[]) returns text language plpgsql security definer set search_path='' as $$
declare result text;
begin
if not exists(select 1 from public.studio_members where user_id=auth.uid() and active and role in ('warehouse_manager','super_admin')) then raise exception 'Depo yetkiniz yok'; end if;
if p_paths is null or cardinality(p_paths)<1 or cardinality(p_paths)>5 or (select count(distinct x) from unnest(p_paths) as x)<>cardinality(p_paths) then raise exception '1 ile 5 arasında farklı fotoğraf zorunludur'; end if;
if exists(select 1 from unnest(p_paths) as x where split_part(x,'/',1)<>p_id::text or not exists(select 1 from storage.objects o where o.bucket_id='warehouse-order-proofs' and o.name=x)) then raise exception 'Sipariş fotoğrafları yüklenmedi veya geçersiz'; end if;
result:=public.warehouse_review_batch(p_id,p_lines,p_approved);
update public.warehouse_batches set proof_paths=p_paths where id=p_id;
return result;
end $$;
revoke all on function private.warehouse_review_with_proofs(uuid,jsonb,boolean,text[]) from public,anon;
grant execute on function private.warehouse_review_with_proofs(uuid,jsonb,boolean,text[]) to authenticated;
create or replace function public.warehouse_review_with_proofs(p_id uuid,p_lines jsonb,p_approved boolean,p_paths text[]) returns text language sql security invoker set search_path='' as $$select private.warehouse_review_with_proofs(p_id,p_lines,p_approved,p_paths)$$;
revoke all on function public.warehouse_review_with_proofs(uuid,jsonb,boolean,text[]) from public,anon;
grant execute on function public.warehouse_review_with_proofs(uuid,jsonb,boolean,text[]) to authenticated;
commit;