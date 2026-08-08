from flask import Flask, render_template, request, redirect, url_for, session,flash
import joblib
import numpy as np
import pandas as pd
from database import users, loan_applications
from flask_bcrypt import Bcrypt
import random
import requests
from dotenv import load_dotenv
import os

load_dotenv()

RESEND_API_KEY = os.getenv("RESEND_API_KEY")

# Create Flask app first
app = Flask(__name__)

# Secret key for session
app.secret_key = "loanapprovalsecretkey"

# Initialize Bcrypt
bcrypt = Bcrypt(app)

# Load model and scaler
model = joblib.load("model/model.pkl")
scaler = joblib.load("model/scaler.pkl")

def generate_otp():
    return str(random.randint(100000,999999))

def send_otp_email(receiver_email, otp):

    url = "https://api.resend.com/emails"

    headers = {
        "Authorization": f"Bearer {RESEND_API_KEY}",
        "Content-Type": "application/json"
    }

    payload = {
        "from": "LoanPredict AI <onboarding@resend.dev>",
        "to": [receiver_email],
        "subject": "Verify Your LoanPredict AI Account",
        "html": f"""
        <h2>Email Verification</h2>

        <p>Your OTP is:</p>

        <h1>{otp}</h1>

        <p>This OTP is valid for 5 minutes.</p>
        """
    }

    response = requests.post(
        url,
        headers=headers,
        json=payload
    )

    return response.status_code == 200

@app.route('/')
def home():
    return render_template('home.html')


@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        name = request.form["name"]
        email = request.form["email"].lower()
        password = request.form["password"]
        confirm = request.form["confirm_password"]

        # Password check
        if password != confirm:
            flash("Passwords do not match", "danger")
            return redirect(url_for("register"))
        # Existing email check
        if users.find_one({"email": email}):
            return render_template(
                "register.html",
                message="Email already exists"
            )

        # Hash password
        hashed_password = bcrypt.generate_password_hash(password).decode("utf-8")

        # Generate OTP
        otp = generate_otp()
        print("Generated OTP:", otp)
        # Save temporarily in session
        session["otp"] = otp

        session["temp_user"] = {
            "name": name,
            "email": email,
            "password": hashed_password,
            "role": "client"
        }
        print("Calling send_otp_email()...")

        success = send_otp_email(email, otp)

        print("Success =", success)


        # Send OTP email
        success = send_otp_email(email, otp)

        if success:
            flash("OTP has been sent to your email.", "success")
            return redirect(url_for("verify_otp"))
        else:
            flash("Unable to send OTP. Please try again.", "danger")
            return redirect(url_for("register"))

    return render_template("register.html")

@app.route("/verify", methods=["GET", "POST"])
def verify_otp():

    if request.method == "POST":

        entered_otp = request.form["otp"]

        if entered_otp == session.get("otp"):

            user = session.get("temp_user")

            users.insert_one({
                "name": user["name"],
                "email": user["email"],
                "password": user["password"],
                "role": user["role"],
                "verified": True
            })

            session.pop("otp", None)
            session.pop("temp_user", None)

            flash("Email verified successfully!", "success")

            return redirect(url_for("login"))

        flash("Invalid OTP!", "danger")

    return render_template("verify_otp.html")


@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form["email"].lower()
        password = request.form["password"]

        user = users.find_one({"email": email})

        if user and bcrypt.check_password_hash(user["password"], password):

            session["name"] = user["name"]
            session["email"] = user["email"]
            session["role"] = user["role"]

            if user["role"] == "admin":
                return redirect(url_for("admin_dashboard"))

            return redirect(url_for("client_dashboard"))

        return render_template(
            "login.html",
            message="❌ Invalid email or password."
        )

    return render_template("login.html")

@app.route("/client/dashboard")
def client_dashboard():

    application = loan_applications.find_one(
        {"user_email": session["email"]}
    )

    return render_template(
        "client_dashboard.html",
        application=application
    )




@app.route("/history")
def history():

    if "email" not in session:
        return redirect(url_for("login"))

    applications = loan_applications.find(
        {"user_email": session["email"]}
    ).sort("created_at", -1)

    return render_template(
        "history.html",
        applications=applications
    )

@app.route("/admin/dashboard")
def admin_dashboard():

    total_users = users.count_documents({"role": "client"})

    total_applications = loan_applications.count_documents({})

    approved = loan_applications.count_documents({"prediction": "Approved"})

    rejected = loan_applications.count_documents({"prediction": "Rejected"})

    applications = list(loan_applications.find())

    return render_template(
        "admin_dashboard.html",
        total_users=total_users,
        total_applications=total_applications,
        approved=approved,
        rejected=rejected,
        applications=applications
    )


@app.route('/view-users')
def view_users():
    return render_template('view_users.html')

print("Predict route called")
@app.route('/predict', methods=['POST'])
def predict():

    print("====== INSIDE PREDICT ROUTE ======")

    try:
        from datetime import datetime

        # =========================
        # GET FORM DATA
        # =========================

        person_age = float(request.form['person_age'])
        person_income = float(request.form['person_income'])
        person_emp_exp = float(request.form['person_emp_exp'])
        loan_amnt = float(request.form['loan_amnt'])
        loan_int_rate = float(request.form['loan_int_rate'])
        loan_percent_income = float(request.form['loan_percent_income'])
        cb_person_cred_hist_length = float(
            request.form['cb_person_cred_hist_length']
        )
        credit_score = float(request.form['credit_score'])

        gender = request.form['gender']
        education = request.form['education']
        ownership = request.form['ownership']
        intent = request.form['intent']
        previous_default = request.form['default']

        print("Form data received successfully")

        # =========================
        # VALIDATION
        # =========================

        # Age
        if person_age < 18 or person_age > 100:
            print("Age validation triggered")

            flash(
                "Age must be between 18 and 100.",
                "danger"
            )

            return redirect(
                url_for("client_dashboard") + "#predict"
            )

        # Income
        if person_income <= 1000:
            print("Income validation triggered")

            flash(
                "Annual income must be greater than 1000.",
                "danger"
            )

            return redirect(
                url_for("client_dashboard") + "#predict"
            )

        # Loan amount
        if loan_amnt <= 1000:
            print("Loan amount validation triggered")

            flash(
                "Loan amount must be greater than 1000.",
                "danger"
            )

            return redirect(
                url_for("client_dashboard") + "#predict"
            )

        # Employment experience
        max_experience = person_age - 15

        if person_emp_exp < 0 or person_emp_exp > max_experience:
            print("Employment experience validation triggered")

            flash(
                f"Employment experience must be between 0 and "
                f"{int(max_experience)} years for your age.",
                "danger"
            )

            return redirect(
                url_for("client_dashboard") + "#predict"
            )

        # Credit score
        if credit_score < 0 or credit_score > 1000:
            print("Credit score validation triggered")

            flash(
                "Credit score must be between 0 and 1000.",
                "danger"
            )

            return redirect(
                url_for("client_dashboard") + "#predict"
            )

        # Credit history
        if cb_person_cred_hist_length < 0 or cb_person_cred_hist_length > 100:
            print("Credit history validation triggered")

            flash(
                "Credit history length must be between 0 and 100 years.",
                "danger"
            )

            return redirect(
                url_for("client_dashboard") + "#predict"
            )

        # Interest rate
        if loan_int_rate < 0:
            print("Interest rate validation triggered")

            flash(
                "Interest rate cannot be negative.",
                "danger"
            )

            return redirect(
                url_for("client_dashboard") + "#predict"
            )

        # Loan percent income
        if loan_percent_income < 0 or loan_percent_income > 1:
            print("Loan percent income validation triggered")

            flash(
                "Loan percent income must be between 0 and 1.",
                "danger"
            )

            return redirect(
                url_for("client_dashboard") + "#predict"
            )

        # =========================
        # ENCODING
        # =========================

        person_gender_male = 1 if gender == "male" else 0

        person_education_Bachelor = (
            1 if education == "Bachelor" else 0
        )

        person_education_Doctorate = (
            1 if education == "Doctorate" else 0
        )

        person_education_High_School = (
            1 if education == "High School" else 0
        )

        person_education_Master = (
            1 if education == "Master" else 0
        )

        # Home ownership
        person_home_ownership_OTHER = (
            1 if ownership == "OTHER" else 0
        )

        person_home_ownership_OWN = (
            1 if ownership == "OWN" else 0
        )

        person_home_ownership_RENT = (
            1 if ownership == "RENT" else 0
        )

        # Loan intent
        loan_intent_EDUCATION = (
            1 if intent == "EDUCATION" else 0
        )

        loan_intent_HOMEIMPROVEMENT = (
            1 if intent == "HOMEIMPROVEMENT" else 0
        )

        loan_intent_MEDICAL = (
            1 if intent == "MEDICAL" else 0
        )

        loan_intent_PERSONAL = (
            1 if intent == "PERSONAL" else 0
        )

        loan_intent_VENTURE = (
            1 if intent == "VENTURE" else 0
        )

        previous_loan_defaults_on_file_Yes = int(previous_default)

        # =========================
        # FEATURE ARRAY
        # =========================

        features = [[

            person_age,
            person_income,
            person_emp_exp,
            loan_amnt,
            loan_int_rate,
            loan_percent_income,
            cb_person_cred_hist_length,
            credit_score,

            person_gender_male,

            person_education_Bachelor,
            person_education_Doctorate,
            person_education_High_School,
            person_education_Master,

            person_home_ownership_OTHER,
            person_home_ownership_OWN,
            person_home_ownership_RENT,

            loan_intent_EDUCATION,
            loan_intent_HOMEIMPROVEMENT,
            loan_intent_MEDICAL,
            loan_intent_PERSONAL,
            loan_intent_VENTURE,

            previous_loan_defaults_on_file_Yes
        ]]

        print("Feature array created")

        # =========================
        # SCALING
        # =========================

        features = scaler.transform(features)

        print("Features scaled")

        # =========================
        # PREDICTION
        # =========================

        prediction = model.predict(features)[0]

        probability = model.predict_proba(features)[0]

        confidence = round(
            max(probability) * 100,
            2
        )

        if prediction == 1:

            result = "Approved"

            result_text = (
                f"✅ LOAN APPROVED "
                f"({confidence}% Confidence)"
            )

        else:

            result = "Rejected"

            result_text = (
                f"❌ LOAN REJECTED "
                f"({confidence}% Confidence)"
            )

        print("Prediction:", result)
        print("Confidence:", confidence)

        # =========================
        # SAVE TO MONGODB
        # =========================

        insert_result = loan_applications.update_one(

            {
                "user_email": session["email"]
            },

            {
                "$set": {

                    "user_name": session.get("name"),
                    "user_email": session.get("email"),

                    "person_age": person_age,
                    "person_income": person_income,
                    "person_emp_exp": person_emp_exp,

                    "loan_amount": loan_amnt,
                    "interest_rate": loan_int_rate,

                    "loan_percent_income":
                        loan_percent_income,

                    "credit_history_length":
                        cb_person_cred_hist_length,

                    "credit_score": credit_score,

                    "gender": gender,
                    "education": education,

                    "home_ownership": ownership,
                    "loan_intent": intent,

                    "previous_default":
                        previous_default,

                    "prediction": result,

                    "confidence": confidence,

                    "created_at": datetime.now()
                }
            },

            upsert=True
        )

        print("MongoDB Saved Successfully")

        print(
            "Matched:",
            insert_result.matched_count
        )

        print(
            "Modified:",
            insert_result.modified_count
        )

        # =========================
        # RESULT PAGE
        # =========================

        return render_template(

            "result.html",

            prediction_text=result_text,

            confidence=confidence,

            loan_amount=loan_amnt,

            income=person_income,

            credit_score=credit_score,

            interest_rate=loan_int_rate
        )

    except Exception as e:

        print("================================")
        print("ERROR IN PREDICT ROUTE:")
        print(e)
        print("================================")

        flash(
            f"Prediction error: {str(e)}",
            "danger"
        )

        return redirect(
            url_for("client_dashboard") + "#predict"
        )

 

@app.route("/admin/management")
def admin_management():

    if session.get("role") != "admin":
        return redirect(url_for("login"))

    all_users = list(users.find())
    all_applications = list(loan_applications.find())

    return render_template(
    "admin_management.html",
    users=all_users,
    applications=all_applications,
    total_users=len(all_users),
    total_applications=len(all_applications)
)

from bson.objectid import ObjectId

@app.route("/delete_user/<id>")
def delete_user(id):

    users.delete_one({
        "_id": ObjectId(id)
    })

    return redirect(url_for("admin_management"))

@app.route("/delete_application/<id>")
def delete_application(id):

    loan_applications.delete_one({
        "_id": ObjectId(id)
    })

    return redirect(url_for("admin_management"))

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/update_profile", methods=["GET", "POST"])
def update_profile():

    if "email" not in session:
        return redirect(url_for("login"))

    user = users.find_one({"email": session["email"]})

    if request.method == "POST":

        name = request.form["name"]
        email = request.form["email"].lower()

        password = request.form["password"]
        confirm = request.form["confirm_password"]

        update_data = {
            "name": name,
            "email": email
        }

        if password != "":

            if password != confirm:
                return render_template(
                    "update_profile.html",
                    user=user,
                    message="Passwords do not match!"
                )

            update_data["password"] = bcrypt.generate_password_hash(password).decode("utf-8")

        users.update_one(
            {"email": session["email"]},
            {"$set": update_data}
        )

        session["name"] = name
        session["email"] = email

        user = users.find_one({"email": email})

        return render_template(
            "update_profile.html",
            user=user,
            message="Profile updated successfully!"
        )

    return render_template(
        "update_profile.html",
        user=user
    )

@app.route("/update_application")
def update_application():

    if "email" not in session:
        return redirect(url_for("login"))

    application = loan_applications.find_one(
        {"user_email": session["email"]},
        sort=[("created_at", -1)]
    )

    return render_template(
    "client_dashboard.html",
    application=application
)

if __name__ == "__main__":
    app.run(debug=True)