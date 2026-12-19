# Recept för att bygga Python-workern (steg 4 / B).
# Byggs med worker/ som kontext, så COPY . . tar med worker.py, gemini_analyzer.py,
# pipeline.py, schema.py och prompt.md. I princip din gamla rot-Dockerfile, men:
#   - ingen Gradio-port (workern har ingen webb — den pratar bara Redis + Gemini)
#   - startar worker.py i stället för app.py

# 1. Liten officiell Python-image (samma som förut).
FROM python:3.13-slim

# 2. Arbetskatalog inuti containern.
WORKDIR /app

# 3. Installera beroenden först (eget lager → cache när bara koden ändras).
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 4. Kopiera in workerns kod.
COPY . .

# 5. Vad som körs när containern startar. -u = obuffrad utskrift, så 'kubectl logs'
#    visar raderna direkt. GEMINI_API_KEY och REDIS_URL kommer in som miljövariabler
#    vid körning – inget bakas in i imagen.
CMD ["python", "-u", "worker.py"]
