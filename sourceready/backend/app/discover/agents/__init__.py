"""Step 1 of Find a source: a team of Claude agents finds public sources for one country and job family.

Ported from Chetan's SourceReady Step 1 (sourceready_full: prompts/, sourceready/pipeline.py, llm.py,
config.py, sanitize.py). The coordinator (pipeline.Run) runs scouts -> analyst -> team lead ->
harvester; each agent is one Claude call with the server-side web search and web fetch tools. Here the
calls go through Draup's Claude on AWS key (the same one the mapper uses), not a direct API key.
The agents' instructions are the .md files in prompts/: edit them there.
"""
