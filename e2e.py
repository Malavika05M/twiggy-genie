import asyncio, json, urllib.request
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
B="http://127.0.0.1:8000"
tok=json.load(urllib.request.urlopen(urllib.request.Request(B+"/api/eval/token",b'{"diet":"veg","allergens":[],"city":"Bengaluru","budget":500}',{"content-type":"application/json"})))["token"]
async def main():
    async with streamablehttp_client(B+"/mcp",headers={"Authorization":"Bearer "+tok}) as (r,w,_):
        async with ClientSession(r,w) as s:
            await s.initialize(); print([t.name for t in (await s.list_tools()).tools])
            for n,a in [("add_to_cart",{"dish_id":"D0001"}),("preview_order",{}),("place_order",{"confirmation_id":"fake"})]:
                x=await s.call_tool(n,a); print(n,x.isError,x.content[0].text[:150])
asyncio.run(main())
