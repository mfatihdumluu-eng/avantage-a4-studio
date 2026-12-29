alter table public.studio_members add column if not exists warehouse_branch text, add column if not exists warehouse_deleted_at timestamptz;
create or replace function private.warehouse_submit_dated_batch(p_id uuid,p_lines jsonb,p_note text,p_order_date date) returns uuid language plpgsql security definer set search_path='' as $function$
declare v uuid; begin if p_order_date is null or not isfinite(p_order_date) then raise exception 'Sipariş tarihi seçin'; end if;
v:=public.warehouse_submit_batch(p_id,p_lines,p_note);
update public.warehouse_batches b set order_date=p_order_date,buyer_name=coalesce((select nullif(m.warehouse_branch,'') from public.studio_members m where m.user_id=auth.uid()),b.buyer_name) where b.id=v and b.buyer_id=auth.uid() and b.status='new'; return v; end $function$;
create or replace function private.studio_bootstrap_admin() returns trigger language plpgsql security definer set search_path='' as $function$
begin if lower(new.email)='mfatihdumluu@gmail.com' and new.email_confirmed_at is not null then
insert into public.studio_members(user_id,role,active) values(new.id,'super_admin',true) on conflict(user_id) do update set role='super_admin',active=true,warehouse_deleted_at=null; end if; return new; end $function$;