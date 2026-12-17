"""Loads .env (the AWS credentials for SSM) before anything reads the environment.
Variables already set in the shell win over .env."""

from dotenv import load_dotenv

load_dotenv(override=False)
