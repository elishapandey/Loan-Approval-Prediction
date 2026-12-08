from flask import Flask, render_template, request, redirect, url_for, session,flash
from datetime import datetime
from bson.objectid import ObjectId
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
BREVO_API_KEY = os.getenv("BREVO_API_KEY")
BREVO_SENDER_EMAIL = os.getenv("BREVO_SENDER_EMAIL")
BREVO_SENDER_NAME = os.getenv("BREVO_SENDER_NAME")

app = Flask(__name__)

app.secret_key = os.getenv("SECRET_KEY")

bcrypt = Bcrypt(app)


model = joblib.load("model/model.pkl")
scaler = joblib.load("model/scaler.pkl")

def generate_otp():
    return str(random.randint(100000,999999))

def send_otp_email(receiver_email, otp):

    try:

        url = "https://api.brevo.com/v3/smtp/email"

        headers = {
            "accept": "application/json",
            "api-key": BREVO_API_KEY,
            "content-type": "application/json"
        }

        data = {
            "sender": {
                "name": BREVO_SENDER_NAME,
                "email": BREVO_SENDER_EMAIL
            },

            "to": [
                {
                    "email": receiver_email
                }
            ],

            "subject": "LoanPredict AI - Email Verification OTP",

            "htmlContent": f"""
            <html>
            <body>

                <h2>LoanPredict AI</h2>

                <p>Hello,</p>

                <p>
                    Thank you for registering with
                    <strong>LoanPredict AI</strong>.
                </p>

                <p>
                    Your verification OTP is:
                </p>

                <h1>{otp}</h1>

                <p>
                    Enter this OTP on the verification
                    page to complete your registration.
                </p>

                <p>
                    <strong>
                    Please do not share this OTP with anyone.
                    </strong>
                </p>

                <br>

                <p>
                    Regards,<br>
                    LoanPredict AI Team
                </p>

            </body>
            </html>
            """
        }

        response = requests.post(
            url,
            headers=headers,
            json=data,
            timeout=10
        )

        print("========== BREVO ==========")
        print("STATUS:", response.status_code)
        print("RESPONSE:", response.text)
        print("============================")

        if response.status_code in [200, 201, 202]:

            print(
                "OTP sent successfully to:",
                receiver_email
            )

            return True

        return False

    except Exception as e:

        print("========== BREVO ERROR ==========")
        print(e)
        print("=================================")

        return False

@app.route('/')
def home():
    return render_template('home.html')


@app.route("/register", methods=["GET", "POST"])
def register():

    print("========== REGISTER START ==========")

    if request.method == "POST":

        try:
            print("Register route reached")

            name = request.form["name"]
            email = request.form["email"]
            password = request.form["password"]

            print("Form data received")
            print("Email:", email)

            # =========================
            # CHECK MONGODB
            # =========================

            existing_user = users.find_one({"email": email})

            print("MongoDB check completed")

            if existing_user:
                flash("Email already registered.", "danger")
                return redirect(url_for("register"))

            # =========================
            # GENERATE OTP
            # =========================

            otp = generate_otp()

            print("Generated OTP:", otp)

            # =========================
            # SEND OTP
            # =========================

            success = send_otp_email(email, otp)

            print("OTP send result:", success)

            if not success:

                flash(
                    "Failed to send OTP. Please try again.",
                    "danger"
                )

                return redirect(url_for("register"))

            # =========================
            # STORE OTP IN SESSION
            # =========================

            session["otp"] = otp
            session["otp_email"] = email
            session["register_name"] = name
            session["register_password"] = password

            print("OTP stored in session")

            print("========== REGISTER END ==========")

            return redirect(url_for("verify_otp"))

        except Exception as e:

            print("========== REGISTER ERROR ==========")
            print(type(e).__name__)
            print(str(e))
            print("====================================")

            flash(
                f"Registration error: {str(e)}",
                "danger"
            )

            return redirect(url_for("register"))

    # GET request
    return render_template("register.html")


@app.route("/verify", methods=["GET", "POST"])
def verify_otp():
    if request.method == "POST":
        entered_otp = request.form["otp"]

        if entered_otp == session.get("otp"):

            # Retrieve registration details from session
            name = session.get("register_name")
            email = session.get("otp_email")
            password = session.get("register_password")

            # Check whether registration data still exists
            if not all([name, email, password]):
                flash("Registration session expired. Please register again.", "danger")
                return redirect(url_for("register"))

            # Hash password before saving
            hashed_password = bcrypt.generate_password_hash(password).decode("utf-8")

            # Save verified user in MongoDB
            users.insert_one({
                "name": name,
                "email": email,
                "password": hashed_password,
                "role": "client",
                "verified": True
            })

            # Clear registration session data
            for key in ("otp", "otp_email", "register_name", "register_password"):
                session.pop(key, None)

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

@app.route('/client/dashboard')
def client_dashboard():

    if session.get("role") != "client":
        return redirect(url_for("login"))



    return render_template(
        "client_dashboard.html",
        application=None,
        edit_mode=False
    )


@app.route('/edit_application')
@app.route('/edit_application')
def edit_application():

    if session.get("role") != "client":
        return redirect(url_for("login"))

    application = loan_applications.find_one({
        "user_email": session.get("email")
    })

    if not application:
        flash("No previous application found.", "danger")
        return redirect(url_for("client_dashboard"))

    return render_template(
        "client_dashboard.html",
        application=application,
        edit_mode=True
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
    print("\n========== PREDICT ROUTE STARTED ==========")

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

        print("\n========== FORM DATA ==========")
        print("Age:", person_age)
        print("Income:", person_income)
        print("Employment experience:", person_emp_exp)
        print("Loan amount:", loan_amnt)
        print("Interest rate:", loan_int_rate)
        print("Loan percent income:", loan_percent_income)
        print("Credit history:", cb_person_cred_hist_length)
        print("Credit score:", credit_score)
        print("Gender:", gender)
        print("Education:", education)
        print("Ownership:", ownership)
        print("Intent:", intent)
        print("Previous default:", previous_default)

        # =========================
        # VALIDATION
        # =========================

        if person_age < 18 or person_age > 100:
            print("STOPPED: Age validation")
            flash("Age must be between 18 and 100.", "danger")
            return redirect(url_for("client_dashboard") + "#predict")

        if person_income <= 1000:
            print("STOPPED: Income validation")
            flash("Annual income must be greater than 1000.", "danger")
            return redirect(url_for("client_dashboard") + "#predict")

        if loan_amnt <= 1000:
            print("STOPPED: Loan amount validation")
            flash("Loan amount must be greater than 1000.", "danger")
            return redirect(url_for("client_dashboard") + "#predict")

        if person_emp_exp < 0:
            print("STOPPED: Employment experience validation")
            flash("Employment experience cannot be negative.", "danger")
            return redirect(url_for("client_dashboard") + "#predict")

        if credit_score < 0 or credit_score > 1000:
            print("STOPPED: Credit score validation")
            flash("Credit score must be between 0 and 1000.", "danger")
            return redirect(url_for("client_dashboard") + "#predict")

        if cb_person_cred_hist_length < 0 or cb_person_cred_hist_length > 100:
            print("STOPPED: Credit history validation")
            flash("Credit history length must be between 0 and 100 years.", "danger")
            return redirect(url_for("client_dashboard") + "#predict")

        if loan_int_rate < 0:
            print("STOPPED: Interest rate validation")
            flash("Interest rate cannot be negative.", "danger")
            return redirect(url_for("client_dashboard") + "#predict")

        if loan_percent_income < 0 or loan_percent_income > 1:
            print("STOPPED: Loan percent income validation")
            flash("Loan percent income must be between 0 and 1.", "danger")
            return redirect(url_for("client_dashboard") + "#predict")

        print("\nAll validations passed.")

        # =========================
        # ENCODING
        # =========================

        person_gender_male = 1 if gender == "male" else 0

        person_education_Bachelor = 1 if education == "Bachelor" else 0
        person_education_Doctorate = 1 if education == "Doctorate" else 0
        person_education_High_School = 1 if education == "High School" else 0
        person_education_Master = 1 if education == "Master" else 0

        person_home_ownership_OTHER = 1 if ownership == "OTHER" else 0
        person_home_ownership_OWN = 1 if ownership == "OWN" else 0
        person_home_ownership_RENT = 1 if ownership == "RENT" else 0

        loan_intent_EDUCATION = 1 if intent == "EDUCATION" else 0
        loan_intent_HOMEIMPROVEMENT = 1 if intent == "HOMEIMPROVEMENT" else 0
        loan_intent_MEDICAL = 1 if intent == "MEDICAL" else 0
        loan_intent_PERSONAL = 1 if intent == "PERSONAL" else 0
        loan_intent_VENTURE = 1 if intent == "VENTURE" else 0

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

        print("\nFeature array created.")
        print("Number of features:", len(features[0]))

        # =========================
        # SCALING
        # =========================

        features = scaler.transform(features)
        print("Features scaled successfully.")

        # =========================
        # PREDICTION
        # =========================

        prediction = model.predict(features)[0]
        probability = model.predict_proba(features)[0]

        confidence = round(max(probability) * 100, 2)

        if prediction == 1:
            result = "Approved"
            result_text = f"LOAN APPROVED ({confidence}% Confidence)"
        else:
            result = "Rejected"
            result_text = f"LOAN REJECTED ({confidence}% Confidence)"

        print("\n========== MODEL RESULT ==========")
        print("Prediction:", result)
        print("Confidence:", confidence)

        # =========================
        # SAVE TO MONGODB
        # =========================

        insert_result = loan_applications.insert_one({
            "user_name": session.get("name"),
            "user_email": session.get("email"),
            "person_age": person_age,
            "person_income": person_income,
            "person_emp_exp": person_emp_exp,
            "loan_amount": loan_amnt,
            "interest_rate": loan_int_rate,
            "loan_percent_income": loan_percent_income,
            "credit_history_length": cb_person_cred_hist_length,
            "credit_score": credit_score,
            "gender": gender,
            "education": education,
            "home_ownership": ownership,
            "loan_intent": intent,
            "previous_default": previous_default,
            "prediction": result,
            "confidence": confidence,
            "created_at": datetime.now()
        })

        session["application_id"] = str(insert_result.inserted_id)

        print("MongoDB saved successfully.")
        print("Application ID:", insert_result.inserted_id)

        # =========================
        # RESULT PAGE
        # =========================

        print("Opening result.html")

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
        print("\n========== PREDICTION ERROR ==========")
        print(type(e).__name__, ":", str(e))
        import traceback
        traceback.print_exc()

        flash(
            f"Prediction error: {str(e)}",
            "danger"
        )

        return redirect(url_for("client_dashboard") + "#predict")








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


@app.route('/update_application', methods=['GET', 'POST'])
def update_application():

    if session.get("role") != "client":
        return redirect(url_for("login"))

    # ==========================================
    # GET → LOAD EXISTING APPLICATION
    # ==========================================

    if request.method == "GET":

        application = loan_applications.find_one({
            "user_email": session.get("email")
        })

        if not application:
            flash("No previous application found.", "danger")
            return redirect(url_for("client_dashboard"))

        return render_template(
            "client_dashboard.html",
            application=application,
            edit_mode=True
        )

    # ==========================================
    # POST → UPDATE EXISTING APPLICATION
    # ==========================================

    try:

        application_id = request.form["application_id"]

        # Find the exact application
        application = loan_applications.find_one({
            "_id": ObjectId(application_id),
            "user_email": session.get("email")
        })

        if not application:
            flash("Application not found.", "danger")
            return redirect(url_for("client_dashboard"))

        # ==========================================
        # GET UPDATED FORM DATA
        # ==========================================

        person_age = float(request.form["person_age"])
        person_income = float(request.form["person_income"])
        person_emp_exp = float(request.form["person_emp_exp"])
        loan_amnt = float(request.form["loan_amnt"])
        loan_int_rate = float(request.form["loan_int_rate"])
        loan_percent_income = float(
            request.form["loan_percent_income"]
        )

        cb_person_cred_hist_length = float(
            request.form["cb_person_cred_hist_length"]
        )

        credit_score = float(
            request.form["credit_score"]
        )

        gender = request.form["gender"]
        education = request.form["education"]
        ownership = request.form["ownership"]
        intent = request.form["intent"]
        previous_default = request.form["default"]

        # ==========================================
        # VALIDATION
        # ==========================================

        if person_age < 18 or person_age > 100:

            flash(
                "Age must be between 18 and 100.",
                "danger"
            )

            return redirect(
                url_for("edit_application")
            )

        if person_income <= 1000:

            flash(
                "Annual income must be greater than 1000.",
                "danger"
            )

            return redirect(
                url_for("edit_application")
            )

        if loan_amnt <= 1000:

            flash(
                "Loan amount must be greater than 1000.",
                "danger"
            )

            return redirect(
                url_for("edit_application")
            )

        max_experience = person_age - 15

        if person_emp_exp < 0 or person_emp_exp > max_experience:

            flash(
                f"Employment experience must be between 0 and "
                f"{int(max_experience)} years for your age.",
                "danger"
            )

            return redirect(
                url_for("edit_application")
            )

        if credit_score < 0 or credit_score > 1000:

            flash(
                "Credit score must be between 0 and 1000.",
                "danger"
            )

            return redirect(
                url_for("edit_application")
            )

        if (
            cb_person_cred_hist_length < 0
            or cb_person_cred_hist_length > 100
        ):

            flash(
                "Credit history length must be between 0 and 100 years.",
                "danger"
            )

            return redirect(
                url_for("edit_application")
            )

        if loan_int_rate < 0:

            flash(
                "Interest rate cannot be negative.",
                "danger"
            )

            return redirect(
                url_for("edit_application")
            )

        if loan_percent_income < 0 or loan_percent_income > 1:

            flash(
                "Loan percent income must be between 0 and 1.",
                "danger"
            )

            return redirect(
                url_for("edit_application")
            )

        # ==========================================
        # ENCODING
        # ==========================================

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

        person_home_ownership_OTHER = (
            1 if ownership == "OTHER" else 0
        )

        person_home_ownership_OWN = (
            1 if ownership == "OWN" else 0
        )

        person_home_ownership_RENT = (
            1 if ownership == "RENT" else 0
        )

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

        previous_loan_defaults_on_file_Yes = int(
            previous_default
        )

        # ==========================================
        # FEATURE ARRAY
        # ==========================================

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

        # ==========================================
        # SCALING
        # ==========================================

        features = scaler.transform(features)

        # ==========================================
        # NEW PREDICTION
        # ==========================================

        prediction = model.predict(features)[0]

        probability = model.predict_proba(features)[0]

        confidence = round(
            max(probability) * 100,
            2
        )

        if prediction == 1:

            prediction_result = "Approved"

            result_text = (
                f"✅ LOAN APPROVED "
                f"({confidence}% Confidence)"
            )

        else:

            prediction_result = "Rejected"

            result_text = (
                f"❌ LOAN REJECTED "
                f"({confidence}% Confidence)"
            )

        print("New prediction:", prediction_result)
        print("New confidence:", confidence)

        # ==========================================
        # UPDATE SAME MONGODB DOCUMENT
        # ==========================================

        update_result = loan_applications.update_one(

            {
                "_id": ObjectId(application_id),
                "user_email": session.get("email")
            },

            {
                "$set": {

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

                    "prediction":
                        prediction_result,

                    "confidence":
                        confidence,

                    "updated_at":
                        datetime.now()
                }
            }
        )

        print("==============================")
        print("APPLICATION UPDATED")
        print("Matched:", update_result.matched_count)
        print("Modified:", update_result.modified_count)
        print("==============================")

        if update_result.matched_count == 0:

            flash(
                "Application could not be updated.",
                "danger"
            )

            return redirect(
                url_for("client_dashboard")
            )

        flash(
            "Application updated successfully.",
            "success"
        )

        # ==========================================
        # RESULT PAGE
        # ==========================================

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

        print("==============================")
        print("UPDATE ERROR:")
        print(e)
        print("==============================")

        flash(
            f"Update error: {str(e)}",
            "danger"
        )

        return redirect(
            url_for("client_dashboard")
        )

if __name__ == "__main__":
    app.run(debug=True)
