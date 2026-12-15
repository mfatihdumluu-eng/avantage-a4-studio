function allowed(member,area){
 const permissions={
  user:['center','studio','order'],
  warehouse_manager:['center','order'],
  admin:['center','studio','order','dashboard','gift','invoice','tv','social'],
  super_admin:['center','studio','order','dashboard','gift','invoice','tv','social','screen']
 };
 return member?.active===true && Object.hasOwn(permissions,member.role) && permissions[member.role].includes(area);
}
async function reviewPoster(client,id,approve){
 if(typeof approve!=='boolean')throw Error('Geçersiz karar');
 const {data,error}=await client.rpc('studio_review_poster',{p_id:id,p_approve:approve});
 if(error||data!==true)throw Error(error?.message||'Afiş artık beklemede değil.');
}
