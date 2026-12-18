# Recept för att bygga en image av Python-appen (steg 1).
# Varje rad blir ett "lager" – oförändrade lager återanvänds från cachen vid ombygge.

# 1. Utgå från en officiell, liten Python-image.
FROM python:3.13-slim

# 2. Arbetskatalog inuti containern. Allt nedan sker härifrån.
WORKDIR /app

# 3. Kopiera BARA requirements.txt först och installera beroenden.
#    Eftersom detta lager bara ändras när requirements.txt ändras, slipper vi
#    installera om alla bibliotek varje gång vi ändrar vår egen kod.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 4. Kopiera in resten av koden (app.py, schema.py, prompt.md, ...).
COPY . .

# 5. Gradio lyssnar på denna port. EXPOSE dokumenterar det (själva öppningen
#    sker med -p vid 'podman run').
EXPOSE 7860

# 6. Få Gradio att lyssna på 0.0.0.0 så appen går att nå utanför containern.
#    Gradio läser denna miljövariabel själv – app.py behöver inte ändras.
ENV GRADIO_SERVER_NAME=0.0.0.0

# 7. Vad som körs när containern startar.
CMD ["python", "app.py"]
