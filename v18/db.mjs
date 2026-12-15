import {PGlite} from '@electric-sql/pglite';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const db=new PGlite();
const id=n=>'00000000-0000-0000-0000-'+String(n).padStart(12,'0');
await db.exec(`
create role authenticated;
create role anon;
create schema auth;
create schema private;
create function auth.uid() returns uuid language sql as $$select current_setting('fixture.uid')::uuid$$;
create table studio_members(user_id uuid,role text,active boolean);
create table studio_media(id uuid);
create table studio_designs(id uuid,title text,content jsonb,shared boolean,approval_status text);
insert into studio_members values ('${id(1)}','user',true),('${id(2)}','admin',true),('${id(3)}','super_admin',true),('${id(4)}','admin',false),('${id(5)}','warehouse_manager',true);
insert into studio_designs(id,approval_status) values ('${id(1)}','pending'),('${id(2)}','pending');
CREATE OR REPLACE FUNCTION private.studio_can_review()
 RETURNS boolean
 LANGUAGE sql
 STABLE SECURITY DEFINER
 SET search_path TO ''
AS $function$select exists(select 1 from public.studio_members where user_id=auth.uid() and role in ('super_admin','admin') and active)$function$
;
CREATE OR REPLACE FUNCTION public.studio_review_poster(p_id uuid, p_approve boolean)
 RETURNS boolean
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$declare changed uuid;begin if not private.studio_can_review() then raise exception 'Yetki yok';end if;update public.studio_designs set approval_status=case when p_approve then 'approved' else 'rejected' end where id=p_id and approval_status='pending' returning id into changed;return changed is not null;end$function$
;
`);
await db.exec(readFileSync(new URL('./permissions.sql',import.meta.url),'utf8'));
async function check(sql,expected){
 const [value]=Object.values((await db.query('select '+sql)).rows[0]);
 assert.equal(value,expected);console.log('PASS',sql,expected)
}
await check("has_function_privilege('anon','studio_review_poster(uuid,boolean)','execute')",false);
await check("has_column_privilege('authenticated','studio_designs','approval_status','UPDATE')",false);
await check("has_table_privilege('authenticated','studio_designs','INSERT')",true);
await db.exec('set role authenticated');
const choose=n=>db.exec("set fixture.uid='"+id(n)+"'");
const rpc=(n,d)=>"studio_review_poster('"+id(n)+"',"+d+")";
for(const n of [1,4,5]){
 await choose(n);await assert.rejects(db.query('select '+rpc(1,true)),/Yetki yok/);console.log('PASS denied',n)
}
await choose(2);await check(rpc(1,true),true);await check(rpc(1,false),false);
await choose(3);await check(rpc(2,false),true);
await db.exec('reset role');
await check("string_agg(approval_status,',' order by id) from studio_designs",'approved,rejected');
await db.close();
