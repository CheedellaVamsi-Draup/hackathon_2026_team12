"""Loads .env before anything reads the environment.

DraupLLMManager reads AWS credentials, the tunnel ports and the region from the environment
when it is first imported, and app.llm_mapper reads the DPD_MAPPER_* settings at import, so
this must run first. Variables already set in the shell win over .env."""

from dotenv import load_dotenv

load_dotenv(override=False)
