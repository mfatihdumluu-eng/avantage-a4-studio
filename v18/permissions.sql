-- Apply only to an isolated copy with the Studio policies installed.
begin;
alter table public.studio_designs enable row level security;
alter table public.studio_media enable row level security;
revoke execute on function public.studio_review_poster(uuid,boolean) from public, anon;
grant execute on function public.studio_review_poster(uuid,boolean) to authenticated;
grant select,insert,delete on public.studio_designs to authenticated;
revoke update on public.studio_designs from public,anon,authenticated;
revoke update(approval_status) on public.studio_designs from public,anon,authenticated;
grant update(title,content,shared) on public.studio_designs to authenticated;
commit;
