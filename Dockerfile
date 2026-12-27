# Match the local venv (playwright 1.66.1) so selectors behave identically.
FROM mcr.microsoft.com/playwright/python:v1.66.1-jammy

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py seed_login.py ./

# browser_profile/ and cookies.json are NOT baked in — mount them as volumes:
#   docker run -v $(pwd)/browser_profile:/app/browser_profile \
#              -v $(pwd)/cookies.json:/app/cookies.json \
#              -v $(pwd)/state.json:/app/state.json youtube-agent

CMD ["python", "main.py"]