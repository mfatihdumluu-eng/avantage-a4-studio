begin;
lock table public.warehouse_products,public.warehouse_orders,public.warehouse_batch_lines,public.warehouse_batches in share row exclusive mode;
do $$begin if exists(select 1 from public.warehouse_batches where status in ('new','waiting')) then raise exception 'Bekleyen veya yeni sipariş mevcut; katalog sıfırlama durduruldu'; end if; if (select count(*) from public.warehouse_products)<>60 then raise exception 'Ürün sayısı onaylanan 60 kayıttan farklı; işlem durduruldu'; end if; end$$;
alter table public.warehouse_batch_lines alter column product_id drop not null;
alter table public.warehouse_orders alter column product_id drop not null;
alter table public.warehouse_batch_lines drop constraint warehouse_batch_lines_product_id_fkey, add constraint warehouse_batch_lines_product_id_fkey foreign key(product_id) references public.warehouse_products(id) on delete set null;
alter table public.warehouse_orders drop constraint warehouse_orders_product_id_fkey, add constraint warehouse_orders_product_id_fkey foreign key(product_id) references public.warehouse_products(id) on delete set null;
delete from public.warehouse_products;
commit;