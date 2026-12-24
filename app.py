# Caster V2
# Developed by Collin Davis
import sqlite3
import threading
from pathlib import Path
import time
from castersecrets import nr_user, nr_pass
from flask import Flask, jsonify, render_template, redirect, request, url_for, make_response, session, send_file, send_from_directory
from moviepy.video.io.VideoFileClip import VideoFileClip
import asyncio
import os
import re
import hashlib
import string
import bleach
import random
import smtplib
from email.message import EmailMessage
from bs4 import BeautifulSoup
import datetime
import base64
from concurrent.futures import ThreadPoolExecutor
import html
# --- Configuration & Database ---

app = Flask(__name__)
app.config['SECRET_KEY'] = nr_pass
app.config['MAX_CONTENT_LENGTH'] = 1 * 1000 * 1000 * 1000

valid_chars = "".join([string.digits, string.ascii_letters, "_"])
valid_pass_chars = "".join([string.digits, string.ascii_letters, string.punctuation])

BASE_DIR = Path(__file__).resolve().parent
print(BASE_DIR)
DB_PATH = BASE_DIR / "data.db"
SCHEMA_PATH = BASE_DIR / "schema.sql"
# Initialize the SQLite database using schema.sql

def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))

init_db()
# --- Helpers ---

def store_post_content(user_id, content):
    sanitized_content = bleach.clean(content, tags=[], attributes={}, protocols=[], strip=True)


def token_generator(size=36, chars=string.ascii_letters + string.digits):
    return ''.join(random.choice(chars) for _ in range(size))


def message_id_generator(size=12, chars=string.digits):
    return ''.join(random.choice(chars) for _ in range(size))


def remove_html_tags(text):
    soup = BeautifulSoup(text, 'html.parser')
    return soup.get_text()
# --- Email Configuration & Helpers ---

SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.ethereal.email")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USER = os.environ.get("SMTP_USER", nr_user)
SMTP_PASS = os.environ.get("SMTP_PASS", nr_pass)
APP_BASE_URL = os.environ.get("APP_BASE_URL")  # e.g. https://yourdomain.com

# Return the configured base URL or fall back to the request root URL

def get_base_url():
    if APP_BASE_URL:
        return APP_BASE_URL.rstrip("/")
    return request.url_root.rstrip("/")

def email_alert(subject, body, to, text_body=None):
    try:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["To"] = to
        msg["From"] = SMTP_USER

        # Plain-text fallback first (improves deliverability & spam scoring)
        msg.set_content(text_body or "Please view this message in an HTML-capable email client.")
        msg.add_alternative(body, subtype="html")

        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASS)
            server.send_message(msg)
    except Exception as e:
        print(f"Email send failed: {e}")


import html as html_lib

# Build a styled HTML email body with an optional action button
def render_email_html(title, message, button_text=None, button_url=None, footer=None):
    safe_title = html_lib.escape(title)
    safe_message = html_lib.escape(message).replace("\n", "<br>")
    safe_footer = html_lib.escape(
        footer or "If you didn't request this email, you can safely ignore it."
    )

    button_html = ""
    if button_text and button_url:
        safe_url = html_lib.escape(button_url, quote=True)
        safe_btn = html_lib.escape(button_text)
        button_html = f"""
        <p style="margin:26px 0 22px;">
          <a href="{safe_url}"
             style="display:inline-block;background-color:#90ee90;color:#000000;
                    text-decoration:none;padding:12px 24px;border-radius:10px;
                    font-family:'Sora',Arial,sans-serif;font-weight:700;font-size:16px;">
            {safe_btn}
          </a>
        </p>
        <p style="margin:0;color:#9ca3af;font-size:12px;line-height:1.5;word-break:break-all;
                  font-family:'Roboto Mono',monospace;">
          Or copy this link into your browser:<br>
          <a href="{safe_url}" style="color:#90ee90;text-decoration:none;">{safe_url}</a>
        </p>
        """

    return f"""<!DOCTYPE html>
<html lang="en">
<body style="margin:0;padding:32px 16px;background-color:#000000;color:#ffffff;font-family:'Roboto Flex',Arial,sans-serif;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background-color:#000000;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0"
               style="max-width:520px;background-color:#050805;border:1px solid #214d26;border-radius:10px;overflow:hidden;">
          <tr>
            <td style="padding:20px 28px;border-bottom:1px solid #214d26;background-color:#000000;">
              <span style="font-family:'Sora',Arial,sans-serif;font-size:20px;font-weight:700;
                           color:#ffffff;letter-spacing:0.02em;">
                Caster
              </span>
            </td>
          </tr>
          <tr>
            <td style="padding:28px;">
              <h1 style="margin:0 0 12px;font-family:'Sora',Arial,sans-serif;font-size:22px;color:#ffffff;">
                {safe_title}
              </h1>
              <p style="margin:0;font-size:15px;line-height:1.6;color:#d1d5db;">
                {safe_message}
              </p>
              {button_html}
              <hr style="border:none;border-top:1px solid #214d26;margin:28px 0 16px;">
              <p style="margin:0;font-size:12px;line-height:1.5;color:#6b7280;">
                {safe_footer}
              </p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""

# Send an account verification email containing a token link
def send_verification_email(to_email, email_token):
    verify_url = f"{get_base_url()}/verifyemail?token={email_token}"
    text = f"Welcome to Caster!\n\nVerify your email by opening this link:\n{verify_url}"
    html_body = render_email_html(
        title="Verify your email",
        message="Welcome to Caster! Click the button below to confirm your email address and finish setting up your account.",
        button_text="Verify Email",
        button_url=verify_url,
        footer="If you didn't create a Caster account, you can safely ignore this message.",
    )
    email_alert(
        "Welcome to Caster — Verify your email",
        html_body,
        to_email,
        text_body=text,
    )
# Convert @mentions to profile links and notify mentioned users
def convert_mentions_to_links(text, postid, sender_username):
    conn = sqlite3.connect("data.db")
    c = conn.cursor()

    # Regular expression to find mentions in the text
    mention_pattern = r'@(\w+)'

    # Function to replace each mention with a link
    def replace_mention_with_link(match):
        username = match.group(1)
        c.execute("SELECT email FROM usercred WHERE username = ?", [username])
        email = c.fetchone()[0]

        with open('static/img/castersmall.png', 'rb') as img_file:
            img_base64 = base64.b64encode(img_file.read()).decode('utf-8')
            print(img_base64)

        body = f"""
        <html>
        <head>
        <link rel="preconnect" href="https://fonts.googleapis.com">
        <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
        <link href="https://fonts.googleapis.com/css2?family=Roboto+Mono:ital,wght@0,100..700;1,100..700&display=swap" rel="stylesheet">
        <style>
        .title {{
            font-family: "Roboto Mono", monospace;
            font-size: 30px;
            color: white;
        }}
        body {{
            background-color: black;
        }}
        </style>
        </head>
        
        <body style="background-color:#000000; padding: 15px;">
        <div style="background-image: url('https://castersocial.com/static/img/casterlogo.png'); width: 40px; height: 40px; background-size: cover;"></div>
        <h1 class='title'>@{sender_username} mentioned you in a post</h1>
        <a href="https://castersocial.com/post?id={postid}">Click to view post</a>
        </body>
        </html>
        """

        email_alert(f"@{sender_username} mentioned you in a post", body, email)
        return f'<a href="/profile?user={username}">@{username}</a>'

    # Use re.sub to replace all mentions with links
    result = re.sub(mention_pattern, replace_mention_with_link, text)

    return result

executor = ThreadPoolExecutor(max_workers=4)

UPLOAD_FOLDER = 'uploads'
VIDEO_FOLDER = 'static/videos'
VIDEO_ALLOWED_EXTENSIONS = {'mp4', 'mov', 'avi', 'mkv'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['VIDEO_FOLDER'] = VIDEO_FOLDER

# Check whether a video filename has an allowed extension
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in VIDEO_ALLOWED_EXTENSIONS


# Ensure the upload and video directories exist
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(VIDEO_FOLDER, exist_ok=True)

# --- Video Processing Helpers ---
def convert_to_high_quality(input_path, output_path):
    def task():
        with VideoFileClip(input_path) as video:
            video = video.resized(height=1080)  # 1080p
            video.write_videofile(output_path, codec='libx264', bitrate='5000k', audio_bitrate="192k")
    threading.Thread(target=task).start()

def convert_to_med_quality(input_path, output_path):
    def task():
        with VideoFileClip(input_path) as video:
            video = video.resized(height=720)  # 720p
            video.write_videofile(output_path, codec='libx264', bitrate='2500k', audio_bitrate="128k")
    threading.Thread(target=task).start()

def convert_to_low_quality(input_path, output_path):
    def task():
        with VideoFileClip(input_path) as video:
            video = video.resized(height=480)  # 480p
            video.write_videofile(output_path, codec='libx264', bitrate='100k', audio_bitrate="64k")
    threading.Thread(target=task).start()


def convert_to_very_low_quality(input_path, output_path):
    def task():
        with VideoFileClip(input_path) as video:
            video = video.resized(height=240)  # 240p
            video.write_videofile(output_path, codec='libx264', bitrate='30k', audio_bitrate="1k")
    threading.Thread(target=task).start()

# --- Page Routes ---
@app.route('/')
def home():
    return render_template('caster.html')


@app.route('/robots.txt')
def robots():
    return send_file("static/other/robots.txt")


@app.route('/favicon.ico')
def favicon():
    return send_file("static/img/castersmall.png")


@app.route('/search')
def search():
    token = request.cookies.get('token')
    print(token)
    if token is not None:
        conn = sqlite3.connect("data.db")
        c = conn.cursor()

        c.execute('SELECT pfp FROM usercred WHERE token = ?', [token])

        try:
            pfp = c.fetchone()[0]
        except TypeError:
            return redirect(url_for('login'))

        return render_template('search.html', pfp=pfp)
    else:
        return redirect(url_for('login'))


@app.route('/profile')
def profile():
    profile_user = request.args.get('user')
    if profile_user is not None:

        return redirect(f"/{profile_user}")
    else:
        token = request.cookies.get('token')

        conn = sqlite3.connect("data.db")

        c = conn.cursor()

        c.execute("SELECT username FROM usercred WHERE token = ?", [token])

        try:
            profile_user = c.fetchone()[0]
        except TypeError:
            return redirect(url_for("login"))

        return redirect(f"/{profile_user}")


@app.route('/<profile_user>')
def smol_profile(profile_user):
    if profile_user == "@":
        return "YOU"
    if profile_user is not None:
        conn = sqlite3.connect("data.db")

        c = conn.cursor()

        c.execute("SELECT pfp, displayname, bio, isveri FROM usercred WHERE username = ?", [profile_user])

        user_data = c.fetchone()
        if user_data is None:
            return render_template("nullprofile.html")

        pfp = user_data[0]
        displayname = user_data[1]
        bio = user_data[2]
        if user_data[3] == "YES":
            isveri = "unset"
        else:
            isveri = "none"

        return render_template('profile.html', profile_user=profile_user, pfp=pfp, displayname=displayname, bio=bio,
                               isveri=isveri)
    else:
        token = request.cookies.get('token')

        conn = sqlite3.connect("data.db")

        c = conn.cursor()

        c.execute("SELECT username FROM usercred WHERE token = ?", [token])

        profile_user = c.fetchone()[0]

        c.execute("SELECT pfp, displayname, bio, isveri FROM usercred WHERE username = ?", [profile_user])

        user_data = c.fetchone()

        pfp = user_data[0]
        displayname = user_data[1]
        bio = user_data[2]
        if user_data[3] == "YES":
            isveri = "unset"
        else:
            isveri = "none"

        return render_template('profile.html', profile_user=profile_user, pfp=pfp, displayname=displayname, bio=bio,
                               isveri=isveri)


@app.route('/create')
def create():
    token = request.cookies.get('token')
    print(token)
    if token is not None:
        conn = sqlite3.connect("data.db")
        c = conn.cursor()

        c.execute('SELECT pfp FROM usercred WHERE token = ?', [token])

        pfp = c.fetchone()[0]
        print(pfp)
        if pfp is None:
            return redirect(url_for('login'))

        return render_template('post.html', pfp=pfp)
    else:
        return redirect(url_for('login'))


@app.route('/settings')
def settings():
    conn = sqlite3.connect("data.db")
    c = conn.cursor()

    token = request.cookies.get('token')

    c.execute("SELECT displayname, pfp, bio FROM usercred WHERE token = ?", [token])
    result = c.fetchone()
    print(result)

    try:
        displayName = result[0]
    except TypeError:
        return redirect(url_for("login"))
    pfp = result[1]
    bio = result[2]

    return render_template('settings.html', displayName=displayName, pfp=pfp, bio=remove_html_tags(bio))


@app.route('/post')
def post():
    post_id = request.args.get("id")

    token = request.cookies.get("token")

    conn = sqlite3.connect("data.db")
    c = conn.cursor()

    c.execute(
        "SELECT username, postcontent, messageid, timestamp, (SELECT COUNT(*) FROM casterposts WHERE refpostid = ?) AS refpost_count FROM casterposts WHERE messageid = ?",
        [post_id, post_id])
    fetchedPost = c.fetchone()

    c.execute("SELECT pfp, displayname, isveri FROM usercred WHERE username = ?", [fetchedPost[0]])
    userinfo = c.fetchone()
    print(userinfo)
    unixtime = round(float(fetchedPost[3]))
    timestamp = datetime.datetime.fromtimestamp(unixtime).strftime('%m/%d/%y %I:%M%p')

    if userinfo is None:
        userinfo = ('static/img/userdefault.png', 'Deleted Account', None)
        fetchedPost = list(fetchedPost)
        fetchedPost[0] = 'deletedaccount'
        fetchedPost = tuple(fetchedPost)
    if userinfo:
        if userinfo[2] == "YES":
            isveri = "unset"
        else:
            isveri = "none"
        pfp = f"{userinfo[0]}"
        handle = f"{fetchedPost[0]}".replace("@", "")
        displayName = f"{userinfo[1]}"
        postContent = f"{fetchedPost[1]}"
        postId = f"{fetchedPost[2]}"
        replys = f"{str(fetchedPost[4])}"
        print()

    c.execute("SELECT pfp FROM usercred WHERE token = ?", [token])

    try:
        user_pfp = c.fetchone()[0]
    except TypeError:
        user_pfp = "static/img/userdefault.png"

    return render_template("viewpost.html", pfp=pfp, handle=handle, displayName=displayName, isveri=isveri,
                           postContent=postContent, post_id=postId, timestamp=timestamp, replys=replys,
                           user_pfp=user_pfp)


@app.route('/login')
def login():
    if request.args.get('message') is not None:
        message = request.args.get('message')
        return render_template('login.html', message=message)
    return render_template('login.html')


@app.route('/signup')
def signup():
    if request.args.get('message') is not None:
        message = request.args.get('message')
        return render_template('signup.html', message=message)
    return render_template('signup.html')


@app.route('/logout')
def logout():
    resp = make_response(redirect(url_for("login")))
    resp.set_cookie('token', '', expires=0)
    return resp
# --- API Routes ---
@app.route("/api/deleteaccount")
def delete_account():
    token = request.cookies.get("token")
    if not token:
        return redirect(url_for("login"))

    with sqlite3.connect(DB_PATH) as conn:
        c = conn.cursor()
        c.execute(
            "SELECT username, email FROM usercred WHERE token = ?",
            [token],
        )
        row = c.fetchone()
        if row is None:
            return redirect(url_for("login"))

        username, email = row

        # Anonymize the user's posts so reply threads stay intact
        c.execute(
            "UPDATE casterposts SET postcontent = ?, username = NULL, videoid = NULL WHERE username = ?",
            ["[Deleted]", username],
        )
        # Remove notifications, pending email tokens, and account record
        c.execute("DELETE FROM casternoti WHERE username = ?", [username])
        c.execute("DELETE FROM emailtokens WHERE email = ?", [email])
        c.execute("DELETE FROM usercred WHERE username = ?", [username])
        conn.commit()

    session.clear()
    resp = make_response(redirect(url_for("login", message="Your account has been deleted.")))
    resp.delete_cookie("token")
    return resp

@app.route('/api/posts')
async def post_api():
    page = int(request.args.get("page"))
    page = page * 15
    conn = sqlite3.connect("data.db")
    c = conn.cursor()

    c.execute("""
            SELECT
            p.username,
            p.postcontent,
            p.messageid,
            p.timestamp,
            (SELECT COUNT(*) FROM casterposts WHERE refpostid = p.messageid) AS refpost_count,
            p.videoid
        FROM
            casterposts p
        ORDER BY 
            timestamp 
            DESC 
            LIMIT 15 OFFSET ?
            """, [page])

    fetchedPosts = c.fetchall()

    posts = []

    for post in fetchedPosts:
        c.execute("SELECT pfp, displayname, isveri FROM usercred WHERE username = ?", [post[0]])

        userinfo = c.fetchone()
        if userinfo is None:
            userinfo = ('static/img/userdefault.png', 'Deleted Account', None)
            post = list(post)
            post[0] = 'deletedaccount'
            post = tuple(post)
        print(userinfo)
        unixtime = round(float(post[3]))
        timestamp = datetime.datetime.fromtimestamp(unixtime).strftime('%m/%d/%y %I:%M%p')
        if userinfo:
            if userinfo[2] == "YES":
                isveri = True
            else:
                isveri = False

            post_data = {
                "pfp": f"{userinfo[0]}",
                "handle": f"@{post[0]}",
                "displayName": f"{userinfo[1]}",
                "isveri": isveri,
                "postContent": f"{post[1]}",
                "postId": f"{post[2]}",
                "timestamp": f"{timestamp}",
                "replys": f"{post[4]}",
                "videoId": f"{post[5]}"
            }
            posts.append(post_data)

    # posts = [
    # {
    # "pfp": "static/img/limeade.png",
    # "handle": "@lime",
    # "displayName": "limeade",
    # "postContent": "This is a test"
    # },
    # {
    # "pfp": "static/img/limeade.png",
    # "handle": "@lime",
    # "displayName": "limeade",
    # "postContent": "comedy is now illegal"
    #         # }
    #     # ]
    return jsonify(posts)


@app.route('/api/searchposts')
async def post_search_api():
    query = request.args.get("query")
    # page = int(request.args.get("page"))
    # page = page * 15
    conn = sqlite3.connect("data.db")
    c = conn.cursor()
    c.execute("""
        SELECT
            p.username,
            p.postcontent,
            p.messageid,
            p.timestamp,
            (SELECT COUNT(*) FROM casterposts WHERE refpostid = p.messageid) AS refpost_count
        FROM
            casterposts p
        WHERE
            p.postcontent LIKE ?
        ORDER BY 
            timestamp 
            DESC 
            LIMIT 15
            """, [query])

    fetchedPosts = c.fetchall()

    posts = []

    for post in fetchedPosts:
        c.execute("SELECT pfp, displayname, isveri FROM usercred WHERE username = ?", [post[0]])

        userinfo = c.fetchone()
        print(userinfo)
        unixtime = round(float(post[3]))
        timestamp = datetime.datetime.fromtimestamp(unixtime).strftime('%m/%d/%y %I:%M%p')
        if userinfo is None:
            userinfo = ('static/img/userdefault.png', 'Deleted Account', None)
            post = list(post)
            post[0] = 'deletedaccount'
            post = tuple(post)
        if userinfo:
            if userinfo[2] == "YES":
                isveri = True
            else:
                isveri = False

            post_data = {
                "pfp": f"{userinfo[0]}",
                "handle": f"@{post[0]}",
                "displayName": f"{userinfo[1]}",
                "isveri": isveri,
                "postContent": f"{post[1]}",
                "postId": f"{post[2]}",
                "timestamp": f"{timestamp}",
                "replys": f"{post[4]}"
            }
            posts.append(post_data)

    # posts = [
    # {
    # "pfp": "static/img/limeade.png",
    # "handle": "@lime",
    # "displayName": "limeade",
    # "postContent": "This is a test"
    # },
    # {
    # "pfp": "static/img/limeade.png",
    # "handle": "@lime",
    # "displayName": "limeade",
    # "postContent": "comedy is now illegal"
    #         # }
    #     # ]
    return jsonify(posts)


@app.route('/api/replyposts')
async def reply_posts_api():
    refid = request.args.get("refid")
    page = int(request.args.get("page"))
    page = page * 15
    conn = sqlite3.connect("data.db")
    c = conn.cursor()

    c.execute("""
        SELECT
            p.username,
            p.postcontent,
            p.messageid,
            p.timestamp,
            (SELECT COUNT(*) FROM casterposts WHERE refpostid = p.messageid) AS refpost_count,
            p.videoid
        FROM
            casterposts p
        WHERE
            refpostid=?
        ORDER BY 
            timestamp 
            DESC 
            LIMIT 15
            OFFSET ?
            """, [refid, page])

    fetchedPosts = c.fetchall()

    posts = []

    for post in fetchedPosts:
        c.execute("SELECT pfp, displayname, isveri FROM usercred WHERE username = ?", [post[0]])

        userinfo = c.fetchone()
        print(userinfo)
        unixtime = round(float(post[3]))
        timestamp = datetime.datetime.fromtimestamp(unixtime).strftime('%m/%d/%y %I:%M%p')
        if userinfo is None:
            userinfo = ('static/img/userdefault.png', 'Deleted Account', None)
            post = list(post)
            post[0] = 'deletedaccount'
            post = tuple(post)
        if userinfo:
            if userinfo[2] == "YES":
                isveri = True
            else:
                isveri = False

            post_data = {
                "pfp": f"{userinfo[0]}",
                "handle": f"@{post[0]}",
                "displayName": f"{userinfo[1]}",
                "isveri": isveri,
                "postContent": f"{post[1]}",
                "postId": f"{post[2]}",
                "timestamp": f"{timestamp}",
                "replys": f"{post[4]}"
            }
            posts.append(post_data)

    # posts = [
    # {
    # "pfp": "static/img/limeade.png",
    # "handle": "@lime",
    # "displayName": "limeade",
    # "postContent": "This is a test"
    # },
    # {
    # "pfp": "static/img/limeade.png",
    # "handle": "@lime",
    # "displayName": "limeade",
    # "postContent": "comedy is now illegal"
    #         # }
    #     # ]
    return jsonify(posts)


@app.route('/api/searchusers')
@app.route('/api/userposts')
def user_post_api():
    user = request.args.get("user")
    page = int(request.args.get("page"))
    page = page * 15
    if user is not None:
        conn = sqlite3.connect("data.db")
        c = conn.cursor()

        c.execute(
            "SELECT username, postcontent, messageid, timestamp FROM casterposts WHERE username = ? ORDER BY timestamp DESC LIMIT 15 OFFSET ?",
            [user, page])

        fetchedPosts = c.fetchall()

        print(fetchedPosts)

        posts = []

        for post in fetchedPosts:
            print(post)
            c.execute("SELECT pfp, displayname, isveri FROM usercred WHERE username = ?", [post[0]])
            userinfo = c.fetchone()
            print(userinfo)
            unixtime = round(float(post[3]))
            timestamp = datetime.datetime.fromtimestamp(unixtime).strftime('%m/%d/%y %I:%M%p')
            if userinfo:
                if userinfo[2] == "YES":
                    isveri = True
                else:
                    isveri = False

                post_data = {
                    "pfp": f"{userinfo[0]}",
                    "handle": f"@{post[0]}",
                    "displayName": f"{userinfo[1]}",
                    "isveri": isveri,
                    "postContent": f"{post[1]}",
                    "postId": f"{post[2]}",
                    "timestamp": f"{timestamp}"
                }
                posts.append(post_data)

        return jsonify(posts)


@app.route('/api/replychain')
def reply_chain_api():
    id = request.args.get("id")
    conn = sqlite3.connect("data.db")
    c = conn.cursor()

    global buildLoop
    buildLoop = True

    posts = []

    while buildLoop:
        c.execute("SELECT username, postcontent, messageid, timestamp, refpostid, videoid FROM casterposts WHERE messageid = ?",
                  [id])

        post = c.fetchone()

        print(post)

        c.execute("SELECT pfp, displayname, isveri FROM usercred WHERE username = ?", [post[0]])
        userinfo = c.fetchone()
        print(userinfo)
        unixtime = round(float(post[3]))
        timestamp = datetime.datetime.fromtimestamp(unixtime).strftime('%m/%d/%y %I:%M%p')
        if userinfo is None:
            userinfo = ('static/img/userdefault.png', 'Deleted Account', None)
            post = list(post)
            post[0] = 'deletedaccount'
            post = tuple(post)
        if userinfo:
            if userinfo[2] == "YES":
                isveri = True
            else:
                isveri = False

            post_data = {
                "pfp": f"{userinfo[0]}",
                "handle": f"@{post[0]}",
                "displayName": f"{userinfo[1]}",
                "isveri": isveri,
                "postContent": f"{post[1]}",
                "postId": f"{post[2]}",
                "timestamp": f"{timestamp}",
                "videoId": f"{post[5]}"
            }
            posts.insert(0, post_data)
            if post[4] is not None:
                buildLoop = True
                id = post[4]
            else:
                buildLoop = False
                print(posts)

    return jsonify(posts)


@app.route('/api/replychain/users')
def reply_chain_users_api():
    id = request.args.get("id")
    conn = sqlite3.connect("data.db")
    c = conn.cursor()

    buildLoop = True
    users = []
    seen_usernames = set()

    while buildLoop:
        c.execute("SELECT username, refpostid FROM casterposts WHERE messageid = ?", [id])
        post = c.fetchone()

        if post:
            username = post[0]
            if username not in seen_usernames:
                c.execute("SELECT pfp, bio, displayname, isveri FROM usercred WHERE username = ?", [username])
                userinfo = c.fetchone()
                if userinfo[3] == "YES":
                    isveri = True
                else:
                    isveri = False
                if userinfo:
                    user_info = {
                        "displayName": userinfo[2],
                        "handle": f"@{username}",
                        "isveri": isveri,
                        "pfp": userinfo[0],
                        "bio": userinfo[1]
                    }
                    users.insert(0, user_info)
                    seen_usernames.add(username)
            if post[1] is not None:
                id = post[1]
            else:
                buildLoop = False
        else:
            buildLoop = False

    return jsonify(users)




@app.route('/api/sendpost', methods=['POST'])
def send_post_api():
    token = request.cookies.get('token')
    if token is not None:
        conn = sqlite3.connect("data.db")

        c = conn.cursor()

        c.execute('SELECT username FROM usercred WHERE token = ?', [token])
        result = c.fetchone()
        if result is None:
            return jsonify({"error": "Unauthorized"}), 401

        username = result[0]
        messageid = token_generator(20)
        postContent = request.form.get('content')  # Retrieve the post content
        file = request.files.get('video')  # Retrieve the video file
        timestamp = time.time()
        print(file)

        if file:
            vid = token_generator(20)
            filename = f"{vid}.mp4"
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(file_path)
            print("part1 done")

            high_quality_path = os.path.join(app.config['VIDEO_FOLDER'], filename)
            med_quality_path = os.path.join(app.config['VIDEO_FOLDER'], f'med_{filename}')
            low_quality_path = os.path.join(app.config['VIDEO_FOLDER'], f'low_{filename}')
            very_low_quality_path = os.path.join(app.config['VIDEO_FOLDER'], f'very_low_{filename}')

            convert_to_high_quality(file_path, high_quality_path),
            convert_to_med_quality(file_path, med_quality_path),
            convert_to_low_quality(file_path, low_quality_path),
            convert_to_very_low_quality(file_path, very_low_quality_path)

            print("part2 done")
        else:
            vid = None

        c.execute(
            'INSERT INTO casterposts (messageid, username, postcontent, timestamp, videoid) VALUES (?, ?, ?, ?, ?)',
            [messageid, username,
             convert_mentions_to_links(bleach.linkify(bleach.clean(postContent)), messageid, username), timestamp, vid])

        conn.commit()
        conn.close()
        return jsonify({"message": "Post successfully created", "postId": f"{messageid}"}), 200
    else:
        return jsonify({"error": "Unauthorized"}), 401

@app.route('/api/deletepost/<post_id>')
def delete_post_api(post_id):
    token = request.cookies.get('token')
    if token is not None:
        conn = sqlite3.connect("data.db")

        c = conn.cursor()

        # Verify the token and get the username and isadmin status
        c.execute('SELECT username, isadmin FROM usercred WHERE token = ?', [token])
        user_info = c.fetchone()
        if user_info is None:
            return jsonify({"error": "Unauthorized"}), 401

        current_username, is_admin = user_info

        # Fetch the post details
        c.execute('SELECT username, videoid FROM casterposts WHERE messageid = ?', [post_id])
        post = c.fetchone()
        if post is None:
            return jsonify({"error": "Post not found"}), 404

        post_username, videoid = post

        # Check if the user is the post owner or an admin
        if current_username != post_username and is_admin != "YES":
            return jsonify({"error": "Unauthorized"}), 401

        # Update the post content and username to indicate deletion
        c.execute(
            'UPDATE casterposts SET postcontent = ?, username = null, videoid = null WHERE messageid = ?',
            ['[Content Deleted]', post_id]
        )

        # If there's an associated video, delete the video files
        if videoid:
            filenames = [
                f"{videoid}.mp4",
                f"med_{videoid}.mp4",
                f"low_{videoid}.mp4",
                f"very_low_{videoid}.mp4"
            ]
            for filename in filenames:
                file_path = os.path.join(app.config['VIDEO_FOLDER'], filename)
                if os.path.exists(file_path):
                    os.remove(file_path)

        conn.commit()
        conn.close()

        return jsonify({"message": "Post successfully anonymized"}), 200
    else:
        return jsonify({"error": "Unauthorized"}), 401


@app.route('/api/sendreplypost', methods=['POST', 'GET'])
def send_reply_post_api():
    token = request.cookies.get('token')
    refid = request.args.get('refid')
    if token is not None:
        conn = sqlite3.connect("data.db")

        c = conn.cursor()

        c.execute('SELECT username FROM usercred WHERE token = ?', [token])

        username = c.fetchone()[0]
        messageid = token_generator(20)
        postContent = request.get_json()['content']
        timestamp = time.time()

        c.execute(
            'INSERT INTO casterposts (messageid, username, postcontent, timestamp, refpostid) VALUES (?, ?, ?, ?, ?)',
            [messageid, username,
             convert_mentions_to_links(bleach.linkify(bleach.clean(postContent)), messageid, username), timestamp,
             refid])

        c.execute("SELECT username FROM casterposts WHERE messageid = ?", [refid])
        ref_username = c.fetchone()[0]
        noticontent = f"@{username} replied to your post! Click to see"
        link = f"post?id={messageid}"

        c.execute('INSERT INTO casternoti (noticontent, link, username) VALUES (?, ?, ?)',
                  [noticontent, link, ref_username])
        conn.commit()
        conn.close()
        return jsonify({"message": "Post successfully created", "postId": f"{messageid}"}), 200
    else:
        return jsonify({"error": "Unauthorized"}), 401


ALLOWED_EXTENSIONS = {'png'}


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


@app.route("/api/uploadpfp", methods=['POST', 'GET'])
def uploadpfp():
    token = request.cookies.get("token")

    conn = sqlite3.connect("data.db")

    c = conn.cursor()

    c.execute('SELECT username FROM usercred WHERE token = ?', [token])

    username = c.fetchone()

    if username is not None:
        file_str = token_generator(25)
        if 'file' not in request.files:
            return jsonify({"message": "No file. Keeping past pfp"}), 200
        file = request.files['file']
        if file.filename == '':
            return jsonify({"message": "No file. Keeping past pfp"}), 200
        if file and allowed_file(file.filename):
            pfp_file_path = os.path.join("static/usrpfp", f"{file_str}.png")
            file.save(pfp_file_path)
            c.execute('UPDATE usercred SET pfp = ? WHERE token = ?', [pfp_file_path, token])
            conn.commit()
            conn.close()
            return jsonify({"message": "File successfully uploaded"}), 200
        else:
            return jsonify({"error": "Invalid file type"}), 400
    else:
        return jsonify({"error": "Unauthorized, invalid token"}), 401


@app.route("/api/updatedisplayname", methods=['POST', 'GET'])
def updatedisplayname():
    displayName = request.get_json()['content']

    if len(displayName) > 26:
        return jsonify({"error": "Display name too big"}), 400
    if len(displayName) < 2:
        return jsonify({"error": "Display name too small"}), 400

    token = request.cookies.get("token")

    conn = sqlite3.connect("data.db")

    c = conn.cursor()

    c.execute('SELECT username FROM usercred WHERE token = ?', [token])

    username = c.fetchone()

    if username is not None:
        c.execute('UPDATE usercred SET displayname = ? WHERE token = ?', [bleach.clean(displayName), token])
        conn.commit()
        conn.close()
        return jsonify({"message": "Display name successfully updated"}), 200
    else:
        return jsonify({"error": "Unauthorized, invalid token"}), 401


@app.route("/api/updatebio", methods=['POST', 'GET'])
def updatebio():
    bio = request.get_json()['content']

    if len(bio) > 160:
        return jsonify({"error": "Bio too big"}), 400

    token = request.cookies.get("token")

    conn = sqlite3.connect("data.db")

    c = conn.cursor()

    c.execute('SELECT username FROM usercred WHERE token = ?', [token])

    username = c.fetchone()

    if username is not None:
        if len(bio) == 0:
            bio = "We don't know much about this person ):"
        c.execute('UPDATE usercred SET bio = ? WHERE token = ?', [bleach.linkify(bleach.clean(bio)), token])
        conn.commit()
        conn.close()
        return jsonify({"message": "Bio successfully updated"}), 200
    else:
        return jsonify({"error": "Unauthorized, invalid token"}), 401

# --- Auth & Email Verification ---
@app.route('/api/validatesignup', methods=['POST', 'GET'])
async def validatesignup():
    username = request.form['username'].lower()
    email = request.form['email']
    password = request.form['password']
    confirm_password = request.form['confirm_password']

    if password == confirm_password:
        try:
            conn = sqlite3.connect("data.db")
        except:
            await asyncio.sleep(4)
            return redirect(request.url)
        c = conn.cursor()
        c.execute("SELECT * FROM usercred WHERE username = ?", [str(username.lower())])
        result = c.fetchone()
        if result is None:
            for char in username:
                if char not in valid_chars:
                    conn.close()
                    return redirect(url_for('signup',
                                            message="Invalid character(s) in username (Only letters, numbers and underscores)"))

            c.execute("SELECT * FROM usercred WHERE email = ?", [str(email)])
            result = c.fetchone()
            if result is None:
                for char in password:
                    if char not in valid_pass_chars:
                        conn.close()
                        return redirect(url_for('signup',
                                                message="Invalid character(s) in password (Only letters, numbers and punctuation)"))

                if len(username) < 2 or len(username) > 22:
                    conn.close()
                    return redirect(url_for('signup', message="Username needs to be between 2 - 22 characters"))

                if len(password) < 8 or len(password) > 52:
                    conn.close()
                    return redirect(url_for('signup', message="Password need to be between 8 - 52 characters"))

                sign_up_token = token_generator()
                h = hashlib.new("SHA256")
                h.update(bytes(password, encoding="utf-8"))
                hashed_password = h.hexdigest()
                c.execute(
                    "INSERT INTO usercred (username, password, token, email, displayname, bio, pfp) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    [username.lower(), hashed_password, sign_up_token, email, username.lower(),
                     f"Hello, world. I'm {username.lower()}.", "static/img/userdefault.png"])
                email_token = token_generator()
                c.execute("INSERT INTO emailtokens (token, email) VALUES (?, ?)", [email_token, email])
                conn.commit()
                conn.close()
                print(email)
                send_verification_email(email, email_token)
                # system_message(f"{username.lower()} signed up with a invalid email", "error")
                return redirect(url_for('login', message="Check your email for a verification message"))

            elif result is not None:
                conn.close()
                return redirect(url_for('signup', message="Email is taken"))

        elif result is not None:
            conn.close()
            return redirect(url_for('signup', message="Username is taken"))

    elif not password == confirm_password:
        return redirect(url_for('signup', message="Passwords do not match"))

# Authenticate user credentials and issue a session token cookie
@app.route('/api/validatelogin', methods=['POST', 'GET'])
async def validatelogin():
    username = request.form['username'].lower()
    password = request.form['password']
    h = hashlib.new("SHA256")
    h.update(bytes(password, encoding="utf-8"))
    hashed_password = h.hexdigest()
    try:
        conn = sqlite3.connect("data.db")
    except:
        await asyncio.sleep(4)
        return redirect(request.url)
    c = conn.cursor()
    c.execute("SELECT * FROM usercred WHERE (username = ? OR email = ?) AND password = ?",
              [str(username), str(username), str(hashed_password)])
    result = c.fetchone()
    if result is None:
        conn.close()
        return redirect(url_for('login', message="Incorrect Username or Password"))

    settoken = result[2]
    c.execute("SELECT veriemail FROM usercred WHERE (username = ? OR email = ?)", [str(username), str(username)])
    result = c.fetchone()
    if result[0] is None:
        conn.close()
        return redirect(url_for('login', message="Please verify your email"))

    resp = make_response(redirect(url_for('home')))
    session.permanent = True
    resp.set_cookie('token', settoken)
    conn.close()
    return resp

# Verify a user's email address using the token from the query string
@app.route('/verifyemail')
def verifyemail():
    try:
        conn = sqlite3.connect("data.db")
    except:
        time.sleep(4)
        return redirect(request.url)

    c = conn.cursor()
    if request.args.get('token') is None:
        conn.close()
        return redirect(url_for('login'))
    else:
        email_token = request.args.get('token')
        c.execute("SELECT * FROM emailtokens WHERE token = ? ", [email_token])
        result = c.fetchone()
        if result is None:
            conn.close()
            return redirect(url_for('login'))
        else:
            c.execute("DELETE FROM emailtokens WHERE token = ?", [email_token])
            c.execute("UPDATE usercred SET veriemail = 'YES' WHERE email = ?", [result[1]])
            conn.commit()
            conn.close()
            return redirect(url_for('login', message="Your email has been verified. You can now log in."))

# --- Media / Video Routes ---
@app.route("/iframe/videoplayer")
def videoplayer():
    v_id = request.args.get("vid")
    req_file = Path(f"static/videos/{v_id}.mp4")
    if req_file.is_file():
        return render_template('player.html', v_id=f"{v_id}.mp4")
    else:
        return render_template('deadplayer.html')

@app.route('/cds/videos/<filename>')
def get_video(filename):
    return send_from_directory(app.config['VIDEO_FOLDER'], filename)


if __name__ == '__main__':
    app.run()
