# PatternComposer 2 as a website (Hugging Face Spaces, Docker, port 7860).
# Put this file, requirements.txt, PatternComposer2.py and the folder pc2 side by side in the Space.
FROM python:3.12-slim

# Inkscape: EPS files for Creative Fabrica / Adobe Stock; fonts: the preview text
RUN apt-get update \
    && apt-get install -y --no-install-recommends inkscape fonts-dejavu-core fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user PATH=/home/user/.local/bin:$PATH PYTHONUNBUFFERED=1 PORT=7860
WORKDIR /home/user/app

COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt
COPY --chown=user PatternComposer2.py .
COPY --chown=user pc2 ./pc2

EXPOSE 7860
CMD ["python", "PatternComposer2.py", "--site"]
