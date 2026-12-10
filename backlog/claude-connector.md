# Backlog: Claude connector

The owner's brief for this item, kept as written. It asks for a plan first, so the approach can be checked before anything is built.

Notes added when it was put on the backlog (10 Dec 2026):

- Earmark has 2 themes (Deconstructivist and Editorial), not 13, so "check it in all 13 themes" means both.
- Check, rather than assume, the current limits on custom connectors per Claude plan (the brief says Free allows one) before writing it into the README.
- Any change from the brief, especially around security, should be explained in plain language and agreed before building.

---

> **Build a Claude connector for Earmark, so I can research my library from any Claude chat.**
>
> Read CLAUDE.md first. Then, before writing code, check the current docs for adding custom connectors to Claude using remote MCP, and the current MCP specification, so we build to today's requirements. Show me a short plan in plain language and wait for my go-ahead.
>
> **What it is**
> - A remote MCP server inside Earmark at `/mcp`, using the official MCP Python SDK if it fits our FastAPI app, over the streamable HTTP transport.
> - Claude reaches it from Anthropic's servers over HTTPS on port 443, which Caddy already serves.
>
> **Security (most important)**
> - Authentication is a single static bearer token in the request header. No OAuth.
> - Store only a hash of the token, never the token itself. Compare it in constant time.
> - The token works only on `/mcp`. It must never log anyone in to the Earmark app.
> - Rate-limit failed attempts, like the login page.
> - If no token exists, or the connector is turned off, `/mcp` returns 404.
> - Never log tokens, and never commit secrets. The repo is public.
>
> **Tools (all read-only, and marked with the read-only hint so I can choose "Always allow")**
> 1. `search_articles(query, keyword?, favourites_only?, limit=10, max 25)`: ranked results across titles, article text, keywords **and my notes**. Each result has id, title, site, author, published and added dates, duration, keywords, favourite, a short matching snippet, any matching notes, the note count, the original link and the Earmark link (`BASE_URL/a/{id}`). Keep results compact. Full text comes from the next tool.
> 2. `get_article(id)`: everything in the search result, plus the full text by paragraph and **every note** with its timestamp (m:ss), its text and the sentence it was attached to.
> 3. `list_keywords()`: every keyword with its article count.
> 4. `library_overview()`: total articles, total listening time, date range, and the 10 most recent titles. This is for a quick "is it working?" test.
>
> Only include articles that have finished voicing. Notes are essential, so never leave them out of any tool.
>
> For search quality, use SQLite FTS5 with bm25 ranking over titles, text, keywords and note text, and keep the index updated when articles or notes are added, edited or deleted. If you think something else is better at our scale (hundreds of articles on a 1-core server), say why first.
>
> **Feed page: a new "Claude connector" card**
> - When off: a short explanation and a **Create key** button.
> - When on:
>   - the connector address to copy, with a copy button;
>   - the new key shown **once**, with a copy button and a note that it won't be shown again;
>   - **Regenerate key**, which invalidates the old key immediately;
>   - **Turn off**;
>   - when it was last used.
> - Short setup steps on the card: in Claude, go to Customize > Connectors, Add, Custom, Web, paste the address and key.
> - Style it like the other cards and check it in all 13 themes. British English, and no em dashes in any copy.
>
> **Testing**
> - Tests for the token rules (wrong key, missing key, turned off, key from before a regenerate) and for each tool's output, including notes.
> - Test locally with the MCP Inspector, or the equivalent, and show me the output of each tool on sample data.
> - After deploying, walk me through adding it in Claude, then we'll ask "How many articles are in my Earmark library?" as the first test.
>
> **Finally:** update CLAUDE.md (features and backlog) and README.md, explaining that the connector works on every Claude plan, including Free, which allows one custom connector. Then commit, push and run the update on the server.
