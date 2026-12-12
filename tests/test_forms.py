from app.appliers.form_apply import plan_form

PROFILE = {"candidate": {"first_name": "Jane", "last_name": "Doe", "email": "j@d.com", "phone": "123",
                         "linkedin": "https://linkedin.com/in/jd", "current_company": "Acme"}}


def f(idx, type_="text", label="", id_="", name="", required=False, value="", tag="input"):
    return {"idx": idx, "type": type_, "tag": tag, "id": id_, "name": name, "label": label,
            "required": required, "value": value, "autocomplete": ""}


def test_greenhouse_like_form_is_filled():
    fields = [f(0, id_="first_name", label="First Name*", required=True), f(1, id_="last_name", label="Last Name*", required=True),
              f(2, "email", id_="email", label="Email*", required=True), f(3, "tel", id_="phone", label="Phone"),
              f(4, "file", id_="resume", label="Resume/CV*", required=True),
              f(5, "textarea", tag="textarea", id_="cover_letter_text", label="Cover Letter")]
    plan = plan_form(fields, PROFILE, "my note")
    assert dict(plan["fills"]) == {0: "Jane", 1: "Doe", 2: "j@d.com", 3: "123", 5: "my note"}
    assert plan["upload_idx"] == 4 and plan["blockers"] == []


def test_lever_full_name_field():
    plan = plan_form([f(0, name="name", label="Full name ✱", required=True), f(1, "file", name="resume", label="Resume/CV")], PROFILE, "n")
    assert plan["fills"] == [(0, "Jane Doe")]


def test_required_terms_box_is_left_to_user():
    fields = [f(0, id_="email", label="Email"), f(1, "file", id_="resume", label="Resume"),
              f(2, "checkbox", label="I certify that all information is accurate", required=True)]
    plan = plan_form(fields, PROFILE, "n")
    assert any("terms/consent" in b for b in plan["blockers"])
    assert 2 not in dict(plan["fills"])


def test_account_and_custom_questions_block():
    plan = plan_form([f(0, "password", label="Create a password"), f(1, "file", label="Resume")], PROFILE, "n")
    assert any("account" in b for b in plan["blockers"])
    plan = plan_form([f(0, label="Do you require visa sponsorship?*", required=True), f(1, "file", label="Resume")], PROFILE, "n")
    assert any("custom question" in b for b in plan["blockers"])
