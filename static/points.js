// 点位选择沿用表单和编号标记样式，编号始终对应服务器原始顺序。
export class PointPicker {
 constructor(root, save) {
  this.root=root;
  this.save=save;
 }
 async select(ids, revision, pointId=null) {
  await this.save(ids,revision);
  if(document.activeElement!==document.body&&!this.root.contains(document.activeElement))return;
  const target=pointId?[...this.root.querySelectorAll('input[type=checkbox]')].find(input=>input.value===pointId):this.root.querySelector('summary');
  target?.focus({preventScroll:true});
 }
 render(plan) {
  this.root.hidden=!plan?.items.length;
  const body=this.root.querySelector('.point-picker-body');
  body.replaceChildren();
  if(!plan?.items.length)return;
  this.root.querySelector('.point-picker-count').textContent=`${plan.ids.length} / ${plan.items.length}`;
  const actions=document.createElement('div');actions.className='point-picker-actions';
  for(const [title,ids,disabled] of [
   ['全选',plan.items.map(item=>item.id),plan.ids.length===plan.items.length],
   ['清空选择',[],plan.ids.length===0],
  ]){
   const button=document.createElement('button');button.type='button';button.className='text-button small';button.textContent=title;
   button.disabled=disabled;button.onclick=()=>this.select(ids,plan.revision);actions.append(button);
  }
  body.append(actions);
  if(plan.reset){const note=document.createElement('p');note.className='fine';note.textContent='学校点位已更新，已恢复全选，请重新核对。';body.append(note);}
  const choices=document.createElement('div');choices.className='point-choices';
  for(const item of plan.items){
   const label=document.createElement('label');label.className='checkbox point-choice';
   const input=document.createElement('input');input.type='checkbox';input.value=item.id;input.checked=plan.ids.includes(item.id);
   label.classList.toggle('is-selected',input.checked);
   const text=document.createElement('span');text.className='point-choice-name';text.textContent=`打卡点 ${item.number}`;
   label.append(input,text);choices.append(label);
   if(item.nearest_m!==null){const detail=document.createElement('small');detail.className='point-choice-distance';detail.textContent=`距最近点 ${item.nearest_m} 米`;label.append(detail);}
   input.onchange=()=>this.select([...choices.querySelectorAll('input:checked')].map(el=>el.value),plan.revision,input.value);
  }
  body.append(choices);
  const hint=document.createElement('p');hint.className='fine point-picker-hint';hint.textContent='编号与地图对应，未选点显示为灰色。';body.append(hint);
 }
}

export function selectedNumbers(plan){
 return plan?.items.filter(item=>plan.ids.includes(item.id)).map(item=>item.number) ?? null;
}
