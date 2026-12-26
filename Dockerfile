FROM python:3.13-slim
WORKDIR /srv
ENV PYTHONUNBUFFERED=1 HOST=0.0.0.0 PORT=8000 HOME=/home/app
RUN useradd --create-home app && mkdir -p /srv/data && chown app /srv/data
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
USER app
# The search model is stored in the image, so the first start needs no download.
RUN python -c "from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2 as M; M()(['ready'])"
COPY app app
COPY web web
COPY knowledge knowledge
COPY business.yaml manage.py ./
VOLUME /srv/data
EXPOSE 8000
HEALTHCHECK --start-period=60s CMD python -c "import urllib.request,os; urllib.request.urlopen('http://127.0.0.1:'+os.environ['PORT']+'/health', timeout=4)"
CMD ["python", "-m", "app"]
