FROM python:3.13-alpine
WORKDIR /app
COPY serve.py .
COPY data data
COPY docs/workspace.schema.json docs/workspace.schema.json
COPY prototypes prototypes
RUN python serve.py --validate
USER 65534
CMD ["python", "serve.py"]
