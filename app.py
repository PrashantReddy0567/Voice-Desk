import os, uuid
import boto3
import psycopg2
from flask import Flask, request, jsonify, render_template_string

app = Flask(__name__)
REGION = os.environ.get("AWS_REGION", "ap-south-1")
BUCKET = os.environ.get("BUCKET_NAME", "voicedesk-audio-prashant-2027")
s3 = boto3.client("s3", region_name=REGION)

HTML = """
<!doctype html>
<html>
<head><title>VoiceDesk</title></head>
<body>
  <h2>VoiceDesk Support Ticket</h2>
  <form action="/tickets" method="post" enctype="multipart/form-data">
    <input name="email" type="email" placeholder="Customer email" required><br><br>
    <input name="subject" type="text" placeholder="Subject" required><br><br>
    <input name="audio" type="file" accept="audio/*" required><br><br>
    <button type="submit">Submit Voice Ticket</button>
  </form>
</body>
</html>
"""

def get_db():
    return psycopg2.connect(
        host=os.environ["DB_HOST"],
        dbname=os.environ.get("DB_NAME", "postgres"),
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASS"],
    )

@app.get("/")
def home():
    return render_template_string(HTML)

@app.get("/health")
def health():
    return jsonify({"status": "ok"}), 200

@app.post("/tickets")
def create_ticket():
    ticket_id = str(uuid.uuid4())[:8]
    email = request.form["email"]
    subject = request.form["subject"]
    audio = request.files["audio"]
    audio_key = f"uploads/{ticket_id}.mp3"

    s3.upload_fileobj(audio, BUCKET, audio_key)

    conn = get_db()
    with conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO tickets (id, customer_email, subject, audio_key) VALUES (%s,%s,%s,%s)",
            (ticket_id, email, subject, audio_key),
        )
    conn.close()
    return jsonify({"ticket_id": ticket_id, "status": "PROCESSING"}), 201

@app.get("/tickets/<ticket_id>")
def get_ticket(ticket_id):
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id, customer_email, subject, sentiment, priority, status, reply_key FROM tickets WHERE id=%s",
            (ticket_id,),
        )
        row = cur.fetchone()
    conn.close()
    if not row:
        return jsonify({"error": "not found"}), 404
    reply_url = (
        s3.generate_presigned_url("get_object", Params={"Bucket": BUCKET, "Key": row[6]}, ExpiresIn=300)
        if row[6] else None
    )
    return jsonify({
        "id": row[0], "email": row[1], "subject": row[2],
        "sentiment": row[3], "priority": row[4], "status": row[5], "reply_audio_url": reply_url
    })

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)