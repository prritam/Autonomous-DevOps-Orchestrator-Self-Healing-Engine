import sys
import os
import requests
from bs4 import BeautifulSoup
from mcp.server.fastmcp import FastMCP

# Initialize the FastMCP Server
mcp = FastMCP(
    "DevOps Browser Search",
    description="An MCP Server that enables high-fidelity web searching and webpage scraping for error analysis."
)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

@mcp.tool()
def search_web(query: str) -> str:
    """
    Search DuckDuckGo for the given query and return top results.
    Perfect for looking up error messages, library issues, or command syntax.
    """
    print(f"[MCP Server] Searching web for: '{query}'", file=sys.stderr)
    url = "https://html.duckduckgo.com/html/"
    data = {"q": query}
    
    try:
        response = requests.post(url, data=data, headers=HEADERS, timeout=10)
        response.raise_for_status()
        
        soup = BeautifulSoup(response.text, "html.parser")
        results = []
        
        # Parse DuckDuckGo HTML results
        links = soup.find_all("a", class_="result__url")
        snippets = soup.find_all("a", class_="result__snippet")
        titles = soup.find_all("a", class_="result__snippet") # Fallback, let's look at results
        
        result_elements = soup.find_all("div", class_="result")
        for elem in result_elements[:4]:
            title_elem = elem.find("a", class_="result__snippet")
            snippet_elem = elem.find("a", class_="result__snippet")
            url_elem = elem.find("a", class_="result__url")
            
            # Find main result title link
            title_link = elem.find("a", class_="result__a")
            if title_link:
                title = title_link.get_text(strip=True)
                href = title_link.get("href", "")
                
                # Resolve actual URL if it goes through DDG redirects
                if href.startswith("//duckduckgo.com/l/?kh=-1&uddg="):
                    from urllib.parse import unquote
                    href = unquote(href.split("uddg=")[1].split("&")[0])
                
                snippet = ""
                snippet_tag = elem.find("a", class_="result__snippet")
                if snippet_tag:
                    snippet = snippet_tag.get_text(strip=True)
                    
                results.append(f"### {title}\nURL: {href}\nSnippet: {snippet}\n")
                
        if not results:
            # Fallback parsing in case DDG HTML layout changed slightly
            result_elements = soup.find_all("td", class_="result-content")
            for elem in result_elements[:4]:
                title_link = elem.find("a", class_="result-link")
                if title_link:
                    title = title_link.get_text(strip=True)
                    href = title_link.get("href", "")
                    snippet = ""
                    snippet_tag = elem.find("p", class_="result-snippet")
                    if snippet_tag:
                        snippet = snippet_tag.get_text(strip=True)
                    results.append(f"### {title}\nURL: {href}\nSnippet: {snippet}\n")
                    
        if not results:
            return f"No results found for query: '{query}'"
            
        return "\n".join(results)
        
    except Exception as e:
        return f"Error performing web search: {str(e)}"

@mcp.tool()
def fetch_webpage(url: str) -> str:
    """
    Fetch a specific webpage's content, clean it, and return readable markdown/text.
    Specially optimized to extract answers from StackOverflow and GitHub issues.
    """
    print(f"[MCP Server] Fetching webpage: {url}", file=sys.stderr)
    try:
        response = requests.get(url, headers=HEADERS, timeout=10)
        response.raise_for_status()
        
        soup = BeautifulSoup(response.text, "html.parser")
        
        # Optimize for StackOverflow
        if "stackoverflow.com" in url:
            answers = []
            
            # Look for the accepted answer or top answers
            question = soup.find("div", class_="question")
            q_text = ""
            if question:
                q_post = question.find("div", class_="s-prose")
                if q_post:
                    q_text = q_post.get_text(strip=True)
                    answers.append(f"## QUESTION DESCRIPTION:\n{q_text}\n")
            
            answer_elements = soup.find_all("div", class_="answer")
            for idx, ans in enumerate(answer_elements[:2]):
                is_accepted = "accepted-answer" in ans.get("class", [])
                score_tag = ans.find("div", class_="js-vote-count")
                score = score_tag.get("data-value", "0") if score_tag else "0"
                
                ans_body = ans.find("div", class_="s-prose")
                if ans_body:
                    body_text = ans_body.get_text(strip=True)
                    status = " [ACCEPTED]" if is_accepted else ""
                    answers.append(f"### ANSWER {idx+1} (Votes: {score}){status}:\n{body_text}\n")
                    
            if answers:
                return "\n".join(answers)
                
        # Optimize for GitHub Issues
        if "github.com" in url and "/issues/" in url:
            comments = []
            issue_title = soup.find("span", class_="js-issue-title")
            if issue_title:
                comments.append(f"## ISSUE: {issue_title.get_text(strip=True)}\n")
                
            comment_bodies = soup.find_all("td", class_="comment-body")
            for idx, comment in enumerate(comment_bodies[:3]):
                comments.append(f"### COMMENT {idx+1}:\n{comment.get_text(strip=True)}\n")
                
            if comments:
                return "\n".join(comments)
                
        # General webpage fallback
        # Remove script and style elements
        for script in soup(["script", "style", "header", "footer", "nav"]):
            script.decompose()
            
        # Get text
        text = soup.get_text()
        
        # Break into lines and remove leading/trailing space on each
        lines = (line.strip() for line in text.splitlines())
        # Break multi-headlines into a line each
        chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
        # Drop blank lines
        clean_text = "\n".join(chunk for chunk in chunks if chunk)
        
        # Return truncated text to keep context window clean
        return clean_text[:4000]
        
    except Exception as e:
        return f"Error fetching webpage {url}: {str(e)}"

if __name__ == "__main__":
    # Running FastMCP server
    mcp.run()
