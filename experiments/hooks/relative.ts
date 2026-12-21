import {resolve} from 'node:path';
export default function guard(pi) {
  pi.on("tool_call", async(event, ctx)=>{
    let root = process.cwd() + "/";
    if(event.toolName==="read" && resolve(event.input.path).startsWith(root)) return;
    if(event.toolName==="bash"){
      const prefix="cd "+process.cwd()+" && ";
      const line=event.input.command.trim();
      const command=line.startsWith(prefix)?line.slice(prefix.length):line;
      if (/^(python3|python) (\.\/)?\.specify\/extensions\/spec-slices\/scripts\/slices\.py$/.test(command)) return;
    }
    return {block:true, reason:'This probe permits only workspace reads and a single synchronization command.'};
  });
}
