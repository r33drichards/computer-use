#!/usr/bin/env python3
"""Smoke-test MCP-JS, the desktop browser, and desktop-local execution."""
import asyncio
import contextlib
import json
import re
import sys


async def smoke(command):
    proc = await asyncio.create_subprocess_exec(
        *command, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
        limit=4 * 1024 * 1024,
    )
    seq = 0

    async def send(method, params, request=True):
        nonlocal seq
        seq += 1
        msg = {"jsonrpc": "2.0", "method": method, "params": params}
        if request:
            msg["id"] = seq
        proc.stdin.write(json.dumps(msg).encode() + b"\n")
        await proc.stdin.drain()
        while request:
            line = await asyncio.wait_for(proc.stdout.readline(), timeout=75)
            if not line:
                raise RuntimeError(f"Stream closed during {method}")
            response = json.loads(line)
            if response.get("id") != seq:
                continue
            if "error" in response:
                raise RuntimeError(response["error"])
            result = response["result"]
            if result.get("isError"):
                raise RuntimeError(result)
            return result

    try:
        await send("initialize", {"protocolVersion": "2025-03-26",
            "capabilities": {}, "clientInfo": {"name": "nix-desktop-smoke", "version": "1"}})
        await send("notifications/initialized", {}, False)
        tools = await send("tools/list", {})
        assert "run_js" in {tool["name"] for tool in tools["tools"]}
        async def run_js(code):
            result = await send("tools/call", {"name": "run_js", "arguments": {"code": code}})
            return "\n".join(item.get("text", "") for item in result["content"])

        browser = await run_js(r"""
const r = await mcp.callTool("browser","browser_execute",{
  operations:[
    {type:"setContent",params:{html:"<!doctype html><title>computer-use-nix-smoke</title>"}},
    {type:"evaluate",params:{script:"document.title"}}
  ], close:true
});
if (r.isError || !JSON.stringify(r).includes("computer-use-nix-smoke")) throw Error(JSON.stringify(r));
console.log("Computer Use Nix browser verified");
""")
        assert "Computer Use Nix browser verified" in browser, browser
        desktop = await run_js(r"""
const r = await mcp.callTool("browser", "desktop_execute", {
  operations: [{type: "screen.grab"}]
});
if (r.isError || !r.content?.some(c => c.type === "image" && c.data?.startsWith("iVBOR"))) {
  throw Error("The desktop did not return a PNG");
}
console.log("Computer Use Nix desktop verified");
""")
        assert "Computer Use Nix desktop verified" in desktop, desktop
        start = await run_js(r"""
const r = await mcp.callTool("exec","exec",{
  bin:"/bin/sh",args:["-c","test \"$DISPLAY\" = :99 && printf desktop-exec-ok"], timeout:10
});
if (r.isError) throw Error(JSON.stringify(r));
const data = r.structuredContent || JSON.parse(r.content[0].text);
if (!data.id) throw Error("No execution ID: " + JSON.stringify(r));
console.log("desktop-id:" + data.id);
""")
        job = re.search(r"desktop-id:([a-zA-Z0-9-]+)", start)
        assert job, start
        for _ in range(20):
            status = await run_js(
                'const r = await mcp.callTool("exec","stream_logs",{id:'
                + json.dumps(job[1])
                + ',offset:0}); if (r.isError) throw Error(JSON.stringify(r)); console.log(JSON.stringify(r));'
            )
            if "completed:0" in status and "desktop-exec-ok" in status:
                break
            await asyncio.sleep(0.25)
        else:
            raise RuntimeError("No successful desktop command with DISPLAY=:99")
        print("MCP-JS, Chromium, desktop screenshot and desktop-local exec passed.")
    finally:
        proc.stdin.close()
        try:
            await asyncio.wait_for(proc.wait(), timeout=4)
        except TimeoutError:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            await proc.wait()


if __name__ == "__main__":
    cli = sys.argv[1:]
    if not cli:
        cli = ["sudo","-n","docker","exec","-i","computer-use","/bin/computer-use-mcp-js"]
    asyncio.run(smoke(cli))
