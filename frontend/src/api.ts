export type Dish = {id:string;name:string;price:number;veg_type:string;allergens:string[]|null}
export type Match = {restaurant_id:string;name:string;cuisine:string;rating:number;dish_name:string;dish_id:string;eta_minutes:number;price:number;veg_type:string}
export type Cart = {total:number;budget:number;issues:string[];items:{dish_id:string;name:string;quantity:number;subtotal:number}[]}
export type Profile = {address:string|null;city:string;diet:string;allergens:string[];budget:number}
export type Data = Partial<Cart> & {swap?:boolean;cart?:Cart;eta_minutes?:number;restaurant?:string;address?:string;city?:string;expires_at?:string;restaurants?:Match[];quantity?:number;dishes?:Dish[];is_open?:boolean;status?:string;order_id?:string}
export type Reply = {planner?:string;usage?:{model:string;error?:string}|null;id:string;message:string;data:Data;tools:string[];ok:boolean}
export const defaults:Profile={city:"Bengaluru",diet:"veg",allergens:[],budget:1000,address:null}
export function reset(){
  for(const key of ["token","orders","guest"]) sessionStorage.removeItem(key)
  location.reload()
}
async function request(path:string, body?:unknown, method=body?"POST":"GET",signal?:AbortSignal){
  const token=sessionStorage.token
  const r=await fetch("/api/"+path,{method,headers:{"Content-Type":"application/json",...(token?{Authorization:"Bearer "+token}:{})},body:JSON.stringify(body),signal})
  if(r.status===401&&token&&!path.startsWith("auth/")) reset()
  if(!r.ok){
    const detail=(await r.json().catch(()=>({}))).detail
    throw new Error(typeof detail==="string"?detail:detail?.[0]?.msg||"Could not reach Genie. Please try again.")
  }
  return r
}
export async function api<T>(path:string,body?:unknown,method?:string):Promise<T>{
  return (await request(path,body,method)).json()
}
export async function login(path:string,body:unknown){
  const {token}=await api<{token:string}>(path,body)
  sessionStorage.token=token
  sessionStorage.guest=String(path==="eval/token")
  sessionStorage.removeItem("orders")
}
export async function* stream(path:string,body?:unknown,signal?:AbortSignal){
  const response=await request(path,body,body?"POST":"GET",signal)
  const reader=response.body!.pipeThrough(new TextDecoderStream()).getReader()
  let buffer=""
  try{
    for(;;){
      const {done,value}=await reader.read()
      if(done) break
      const lines=(buffer+value).split("\n")
      buffer=lines.pop()!
      for(const line of lines) if(line.trim())yield JSON.parse(line.replace(/^data: /,""))
    }
  }finally{reader.releaseLock()}
}
export async function chat(message:string,reply_to:string|undefined,progress:(s:string)=>void):Promise<Reply>{
  for await(const e of stream("chat?stream=true",{message,reply_to})){
    if(e.event==="tool_start") progress(e.tool)
    if(e.event==="tool_end") progress("")
    if(e.event==="reply") return e
  }
  throw new Error("Connection interrupted. Check your cart before retrying.")
}
