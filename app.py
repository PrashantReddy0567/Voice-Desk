import os, uuid
import boto3
import psycopg2
from flask import Flask, request, jsonify, redirect, render_template_string

app = Flask(__name__)
REGION = os.environ.get("AWS_REGION", "ap-south-1")
BUCKET = os.environ.get("BUCKET_NAME", "voicedesk-audio-prashant-2027")
s3 = boto3.client("s3", region_name=REGION)

HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>VoiceDesk — Audio Support</title>
  <script src="https://cdn.tailwindcss.com"></script>
</head>
<body class="min-h-screen flex flex-col bg-[#f5f5f7] text-slate-800">
  <main class="flex-1 flex flex-col items-center justify-center px-4 py-12">
    <div class="w-full max-w-3xl text-center">
      <h1 class="text-4xl font-bold tracking-tight text-slate-900">VoiceDesk AI</h1>
      <p class="mt-2 text-lg text-slate-600">
        Upload or record customer audio tickets — sentiment analysis &amp; automated Polly voice replies
      </p>

      <div class="mt-6 grid grid-cols-1 sm:grid-cols-2 gap-3 max-w-xl mx-auto text-left">
        <input id="emailInput" type="email" required placeholder="Customer email"
          class="rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-[#e5322d]" />
        <input id="subjectInput" type="text" required placeholder="Ticket subject"
          class="rounded-lg border border-slate-300 bg-white px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-[#e5322d]" />
      </div>

      <section id="dropZone" class="mt-7 flex flex-col items-center">
        <div class="flex items-center gap-2">
          <label for="audioInput"
            class="cursor-pointer bg-[#e5322d] hover:bg-[#c92622] text-white font-semibold text-xl px-12 py-5 rounded-xl shadow-md transition">
            Select audio
          </label>
          <button id="recordBtn" type="button" title="Record from mic"
            class="h-14 w-14 rounded-full bg-[#e5322d] hover:bg-[#c92622] text-white flex items-center justify-center shadow-md">
            🎙️
          </button>
        </div>
        <input id="audioInput" type="file" accept="audio/*,.mp3,.wav,.webm" class="hidden" />
        <p class="mt-3 text-sm text-slate-500">or drop audio files here</p>

        <div id="recBar" class="hidden mt-4 flex items-center gap-3 bg-white px-4 py-2.5 rounded-lg border border-slate-200 shadow-sm">
          <span class="text-sm font-medium text-red-600">Recording...</span>
          <button id="stopBtn" type="button" class="px-3 py-1 rounded bg-slate-900 text-white text-sm">Stop</button>
        </div>

        <audio id="audioPreview" controls class="hidden mt-4 w-full max-w-md"></audio>

        <button id="submitBtn" type="button" disabled
          class="mt-5 px-6 py-2.5 rounded-lg bg-slate-900 text-white font-medium disabled:opacity-40">
          Submit Audio Ticket
        </button>
        <p id="statusMsg" class="mt-3 text-sm font-medium text-slate-700"></p>
      </section>
    </div>

    <section class="w-full max-w-4xl mt-14">
      <div class="flex items-center justify-between mb-3">
        <h2 class="text-lg font-semibold text-slate-900">Tickets &amp; Polly Replies</h2>
        <button id="refreshBtn" type="button" class="text-sm text-[#e5322d] font-medium hover:underline">Refresh</button>
      </div>
      <div id="ticketsList" class="space-y-3"></div>
    </section>
  </main>

  <footer class="bg-white border-t border-slate-200 py-3 px-6 text-xs text-slate-500 flex justify-between">
    <span>VoiceDesk • AWS Capstone</span>
    <span>Transcribe → Comprehend → Polly</span>
  </footer>

  <script>
    const audioInput = document.getElementById("audioInput");
    const dropZone = document.getElementById("dropZone");
    const audioPreview = document.getElementById("audioPreview");
    const submitBtn = document.getElementById("submitBtn");
    const statusMsg = document.getElementById("statusMsg");
    const ticketsList = document.getElementById("ticketsList");
    const recordBtn = document.getElementById("recordBtn");
    const stopBtn = document.getElementById("stopBtn");
    const recBar = document.getElementById("recBar");

    let selectedFile = null;
    let mediaRecorder = null;
    let chunks = [];

    function setAudioFile(file) {
      selectedFile = file;
      audioPreview.src = URL.createObjectURL(file);
      audioPreview.classList.remove("hidden");
      submitBtn.disabled = false;
      statusMsg.textContent = `Selected: ${file.name}`;
    }

    audioInput.onchange = (e) => e.target.files[0] && setAudioFile(e.target.files[0]);
    dropZone.ondragover = (e) => e.preventDefault();
    dropZone.ondrop = (e) => {
      e.preventDefault();
      if (e.dataTransfer.files[0]) setAudioFile(e.dataTransfer.files[0]);
    };

    recordBtn.onclick = async () => {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        mediaRecorder = new MediaRecorder(stream, { mimeType: "audio/webm" });
        chunks = [];
        mediaRecorder.ondataavailable = (e) => e.data.size && chunks.push(e.data);
        mediaRecorder.onstop = () => {
          const blob = new Blob(chunks, { type: "audio/webm" });
          setAudioFile(new File([blob], `mic-${Date.now()}.webm`, { type: "audio/webm" }));
          stream.getTracks().forEach((t) => t.stop());
          recBar.classList.add("hidden");
        };
        mediaRecorder.start();
        recBar.classList.remove("hidden");
      } catch {
        statusMsg.textContent = "Mic requires HTTPS, localhost, or Chrome insecure-origin flag for HTTP ALB.";
      }
    };
    stopBtn.onclick = () => mediaRecorder && mediaRecorder.state === "recording" && mediaRecorder.stop();

    submitBtn.onclick = async () => {
      const email = document.getElementById("emailInput").value.trim();
      const subject = document.getElementById("subjectInput").value.trim();
      if (!email || !subject || !selectedFile) {
        statusMsg.textContent = "Enter email, subject, and select or record audio.";
        return;
      }
      const fd = new FormData();
      fd.append("email", email);
      fd.append("subject", subject);
      fd.append("audio", selectedFile);
      statusMsg.textContent = "Uploading audio ticket...";
      const res = await fetch("/tickets", { method: "POST", body: fd });
      statusMsg.textContent = res.ok
        ? "Uploaded! Transcribing, analyzing sentiment & generating Polly reply..."
        : "Upload failed.";
      loadTickets();
    };

    async function loadTickets() {
      const res = await fetch("/api/tickets");
      if (!res.ok) return;
      const rows = await res.json();
      ticketsList.innerHTML = rows.map((t) => `
        <div class="bg-white p-4 rounded-xl border border-slate-200 shadow-sm">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <div>
              <span class="font-mono text-xs text-slate-500">#${t.id}</span>
              <span class="ml-2 font-semibold text-sm text-slate-900">${t.subject || ""}</span>
              <span class="ml-2 text-xs text-slate-500">${t.email || ""}</span>
            </div>
            <div class="flex gap-2 text-xs font-semibold">
              <span class="px-2 py-0.5 rounded bg-slate-100">${t.status || "PROCESSING"}</span>
              <span class="px-2 py-0.5 rounded ${t.sentiment === "NEGATIVE" ? "bg-red-100 text-red-700" : "bg-emerald-100 text-emerald-700"}">${t.sentiment || "PENDING"}</span>
              <span class="px-2 py-0.5 rounded bg-amber-100 text-amber-800">${t.priority || "NORMAL"}</span>
            </div>
          </div>
          ${t.reply_key || t.status === "COMPLETED"
            ? `<div class="mt-3 flex items-center gap-3">
                 <audio controls preload="none" class="w-full" src="/api/tickets/${t.id}/audio"></audio>
                 <a href="/api/tickets/${t.id}/audio" download class="text-xs font-semibold text-[#e5322d] whitespace-nowrap hover:underline">Download MP3</a>
               </div>`
            : `<p class="mt-2 text-xs text-slate-500">Generating Polly voice reply...</p>`}
        </div>
      `).join("");
    }

    document.getElementById("refreshBtn").onclick = loadTickets;
    loadTickets();
    setInterval(loadTickets, 8000);
  </script>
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
    ext = os.path.splitext(audio.filename or "")[1].lower()
    if ext not in {".mp3", ".wav", ".webm", ".ogg", ".m4a"}:
        ext = ".mp3"
    audio_key = f"uploads/{ticket_id}{ext}"

    s3.upload_fileobj(audio, BUCKET, audio_key)

    conn = get_db()
    with conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO tickets (id, customer_email, subject, audio_key) VALUES (%s,%s,%s,%s)",
            (ticket_id, email, subject, audio_key),
        )
    conn.close()
    return jsonify({"ticket_id": ticket_id, "status": "PROCESSING"}), 201

@app.get("/api/tickets")
def list_tickets():
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id, customer_email, subject, sentiment, priority, status, reply_key FROM tickets ORDER BY id DESC LIMIT 20"
        )
        rows = cur.fetchall()
    conn.close()
    return jsonify([
        {
            "id": r[0], "email": r[1], "subject": r[2],
            "sentiment": r[3], "priority": r[4], "status": r[5], "reply_key": r[6]
        }
        for r in rows
    ])

@app.get("/api/tickets/<ticket_id>/audio")
def ticket_audio(ticket_id):
    conn = get_db()
    with conn.cursor() as cur:
        cur.execute("SELECT reply_key FROM tickets WHERE id=%s", (ticket_id,))
        row = cur.fetchone()
    conn.close()
    key = (row[0] if row and row[0] else f"replies/{ticket_id}.mp3")
    url = s3.generate_presigned_url(
        "get_object", Params={"Bucket": BUCKET, "Key": key}, ExpiresIn=300
    )
    return redirect(url, code=302)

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
