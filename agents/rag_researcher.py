import asyncio
import sys
import os
import re
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from state import AgentState

async def mcp_research(query: str):
    """Async researcher client that spawns and calls the DevOps Browser Search MCP Server."""
    mcp_server_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mcp_server.py")
    server_params = StdioServerParameters(
        command=sys.executable,
        args=[mcp_server_path]
    )
    
    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            # Initialize the session
            await session.initialize()
            
            # Step 1: Perform high-fidelity web search via MCP tool
            print(f"    🔍 Spawning MCP Client and calling 'search_web'...")
            search_result = await session.call_tool("search_web", arguments={"query": query})
            search_text = search_result.content[0].text
            
            # Step 2: Look for high-value sources (StackOverflow / GitHub) to deep-scrape
            urls = re.findall(r'(https?://[^\s)]+)', search_text)
            high_value_urls = [u for u in urls if "stackoverflow.com" in u or "github.com" in u]
            
            detailed_context = ""
            if high_value_urls:
                target_url = high_value_urls[0]
                print(f"    🌐 High-value DevOps source detected: {target_url}")
                print(f"    📥 Calling 'fetch_webpage' tool to pull full solution details...")
                fetch_result = await session.call_tool("fetch_webpage", arguments={"url": target_url})
                detailed_context = fetch_result.content[0].text
                
            combined = f"--- General Web Search Results ---\n{search_text}\n\n--- Deep Scrape of High-Value Solution ---\n{detailed_context}"
            return combined

def research_node(state: AgentState):
    issue_summary = state.get("issue_summary", "")
    print(f"\n[2. RAG Researcher] Initiating Browser Search via Local MCP Server...")
    
    query = f"how to fix {issue_summary} windows powershell"
    
    try:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None
            
        if loop and loop.is_running():
            # Spawning in a thread with a fresh loop to avoid loop conflicts inside FastAPI
            import threading
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor() as executor:
                def run_in_new_loop():
                    new_loop = asyncio.new_event_loop()
                    try:
                        return new_loop.run_until_complete(mcp_research(query))
                    finally:
                        new_loop.close()
                context = executor.submit(run_in_new_loop).result()
        else:
            context = asyncio.run(mcp_research(query))
    except Exception as e:
        context = f"Failed to query local MCP Search Server: {e}"
        print(f"    ❌ MCP Error: {e}")
        
    print(f"    ✅ Research complete. Context gathered: {len(context)} chars")
    return {"research_context": context[:3000]} # Cap to keep LLM context clean
