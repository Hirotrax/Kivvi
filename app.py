import os, json, time
from flask import Flask, render_template, jsonify, request, redirect, url_for, session, flash, send_from_directory
from werkzeug.utils import secure_filename
from random import choice
import stripe

# ------------------- CONFIG -------------------
FLASK_SECRET = os.environ.get("FLASK_SECRET","dev_secret_change_me")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD","admin123")
STRIPE_SECRET_KEY = os.environ.get("STRIPE_SECRET_KEY")
STRIPE_PUBLISHABLE_KEY = os.environ.get("STRIPE_PUBLISHABLE_KEY")
UPLOAD_FOLDER = os.path.join("static","uploads")
ALLOWED_EXT = {"png","jpg","jpeg","gif","webp"}

os.makedirs("templates", exist_ok=True)
os.makedirs("static", exist_ok=True)
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# ------------------- STRIPE -------------------
if STRIPE_SECRET_KEY:
    stripe.api_key = STRIPE_SECRET_KEY

# ------------------- DEFAULT PRODUCTS -------------------
if not os.path.exists("products.json"):
    default_products = [
        {"id":1,"title":"Wireless Charger","description":"Fast wireless charging pad.","price":25.99,"image":"/static/uploads/sample1.jpg"},
        {"id":2,"title":"Smart LED Watch","description":"Trendy LED smartwatch.","price":39.99,"image":"/static/uploads/sample2.jpg"}
    ]
    with open("products.json","w") as f: json.dump(default_products,f,indent=2)
    open(os.path.join(UPLOAD_FOLDER,"sample1.jpg"),"wb").close()
    open(os.path.join(UPLOAD_FOLDER,"sample2.jpg"),"wb").close()

# ------------------- HELPERS -------------------
def load_products():
    with open("products.json") as f: return json.load(f)
def save_products(products):
    with open("products.json","w") as f: json.dump(products,f,indent=2)
def next_id(products):
    return max((p.get("id",0) for p in products), default=0)+1
def allowed_file(filename):
    return "." in filename and filename.rsplit(".",1)[1].lower() in ALLOWED_EXT
def save_upload(file_storage):
    if not file_storage: return None
    filename = secure_filename(file_storage.filename)
    if filename == "" or not allowed_file(filename): return None
    base, ext = os.path.splitext(filename)
    timestamp = str(int(time.time()))
    filename = f"{base}_{timestamp}{ext}"
    dest = os.path.join(UPLOAD_FOLDER,filename)
    file_storage.save(dest)
    return f"/{UPLOAD_FOLDER}/{filename}"

# ------------------- GRADIENTS -------------------
GRADIENTS = [
    ("#ff9a9e","#fad0c4"),("#a18cd1","#fbc2eb"),("#f6d365","#fda085"),
    ("#43e97b","#38f9d7"),("#30cfd0","#330867"),("#ffecd2","#fcb69f"),
    ("#fbc2eb","#a6c1ee"),("#667eea","#764ba2")
]
def get_text_color(start,end):
    def hex_to_rgb(h): return tuple(int(h[i:i+2],16) for i in (1,3,5))
    r,g,b = hex_to_rgb(start)
    avg=(r+g+b)/3
    return "#111" if avg>128 else "#fff"

# ------------------- FLASK APP -------------------
app = Flask(__name__)
app.secret_key = FLASK_SECRET

# ------------------- ROUTES -------------------
@app.route("/")
def home():
    products = load_products()
    for p in products:
        p["gradient_start"], p["gradient_end"]=choice(GRADIENTS)
        p["text_color"]=get_text_color(p["gradient_start"],p["gradient_end"])
    return render_template("index.html",products=products,stripe_key=STRIPE_PUBLISHABLE_KEY,year=time.localtime().tm_year)

@app.route("/static/uploads/<path:filename>")
def uploaded_file(filename): return send_from_directory(UPLOAD_FOLDER,filename)

# ------------------- STRIPE CHECKOUT -------------------
@app.route("/create-checkout-session", methods=["POST"])
def create_checkout_session():
    if not STRIPE_SECRET_KEY: return jsonify({"error":"Stripe not configured"}),400
    data = request.get_json()
    title = data.get("title","Product")
    price = int(float(data.get("price",0))*100)  # cents
    try:
        session_stripe = stripe.checkout.Session.create(
            payment_method_types=['card'],
            line_items=[{"price_data":{"currency":"usd","product_data":{"name":title},"unit_amount":price},"quantity":1}],
            mode='payment',
            success_url=request.host_url + 'success',
            cancel_url=request.host_url + 'cancel'
        )
        return jsonify({"id":session_stripe.id})
    except Exception as e:
        return jsonify({"error": str(e)}), 400

@app.route("/success")
def success(): return render_template("success.html")
@app.route("/cancel")
def cancel(): return render_template("cancel.html")

# ------------------- CONTACT FORM -------------------
@app.route("/contact", methods=["POST"])
def contact():
    data = request.get_json()
    # You can integrate SMTP/SendGrid here
    name = data.get("name")
    email = data.get("email")
    message = data.get("message")
    print(f"Contact form: {name} ({email}) - {message}")  # placeholder
    return jsonify({"message":"Message received! We will contact you soon."})

# ------------------- ADMIN -------------------
def require_admin(): return session.get("admin_logged")==True

@app.route("/admin",methods=["GET"])
def admin_index():
    if not require_admin(): return render_template("admin_login.html")
    products=load_products()
    return render_template("admin_dashboard.html",products=products,suggestions=None)

@app.route("/admin/login",methods=["POST"])
def admin_login():
    if request.form.get("password")==ADMIN_PASSWORD:
        session["admin_logged"]=True
        return redirect(url_for("admin_index"))
    flash("Wrong password")
    return redirect(url_for("admin_index"))

@app.route("/admin/logout")
def admin_logout():
    session.pop("admin_logged",None)
    return redirect("/")

@app.route("/admin/add",methods=["POST"])
def admin_add():
    if not require_admin(): return redirect(url_for("admin_index"))
    products=load_products()
    title=request.form.get("title","Untitled")
    price=float(request.form.get("price") or 0)
    desc=request.form.get("description","")
    image_file=request.files.get("image_file")
    image_url=request.form.get("image_url","").strip()
    image_path = save_upload(image_file) if image_file else image_url or "/static/uploads/placeholder.png"
    products.append({"id":next_id(products),"title":title,"description":desc,"price":price,"image":image_path})
    save_products(products)
    return redirect(url_for("admin_index"))

@app.route("/admin/delete",methods=["POST"])
def admin_delete():
    if not require_admin(): return redirect(url_for("admin_index"))
    pid=int(request.form.get("id"))
    products=[p for p in load_products() if p.get("id")!=pid]
    save_products(products)
    return redirect(url_for("admin_index"))

@app.route("/admin/edit",methods=["GET"])
def admin_edit():
    if not require_admin(): return redirect(url_for("admin_index"))
    pid=int(request.args.get("id"))
    products=load_products()
    p=next((x for x in products if x.get("id")==pid),None)
    if not p: flash("Product not found"); return redirect(url_for("admin_index"))
    return render_template("edit.html",p=p)

@app.route("/admin/update",methods=["POST"])
def admin_update():
    if not require_admin(): return redirect(url_for("admin_index"))
    pid=int(request.form.get("id"))
    products=load_products()
    for p in products:
        if p.get("id")==pid:
            p["title"]=request.form.get("title")
            p["price"]=float(request.form.get("price") or 0)
            p["description"]=request.form.get("description") or p.get("description")
            image_file=request.files.get("image_file")
            image_url=request.form.get("image_url","").strip()
            if image_file and image_file.filename: p["image"]=save_upload(image_file)
            elif image_url: p["image"]=image_url
            break
    save_products(products)
    return redirect(url_for("admin_index"))

# ------------------- RUN -------------------
if __name__=="__main__":
    print("Starting full dropshipping app with Stripe & Contact at http://127.0.0.1:5000")
    app.run(debug=True)
