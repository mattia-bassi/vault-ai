FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir nltk==3.8.1 redis==5.0.1
RUN python -c "import nltk; nltk.download('wordnet'); nltk.download('omw-1.4')"
COPY . .
CMD ["python", "main.py"]
