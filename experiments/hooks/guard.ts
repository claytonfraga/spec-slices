import {resolve} from 'node:path';
export default function guard(pi) {
  pi.on("tool_call", async(event, ctx)=>{
    let root = process.cwd() + "/";
    if(event.toolName==="read" && resolve(event.input.path).startsWith(root)) return;
    if(event.toolName==="bash" && /^(python3|python) (\.\/)?\.specify\/extensions\/spec-slices\/scripts\/slices\.py$/.test(event.input.command.trim())) return;
    return {block:true, reason:'This probe permits only workspace reads and a single synchronization command.'};
  });
}
