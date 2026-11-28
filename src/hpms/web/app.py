"""Web interface (presentation layer). Uses the same services as the command-line menus.

Like the CLI, there is no login: the user picks a role, and Doctor/Nurse also give a staff ID
(simulated identity selection, D3). Every page only calls services; it never edits JSON or
domain objects directly (PKG-01).
"""
from __future__ import annotations

import os
import secrets
from datetime import date, datetime, time
from functools import wraps
from typing import Optional

from flask import (Flask, flash, g, redirect, render_template, request, session, url_for)

from .. import config
from ..model import (AppointmentStatus, ConflictError, Doctor, HPMSError, InpatientBill, Nurse,
                     PatientStatus, StaffRole, ValidationError)
from ..model.common import to_date
from ..services import Services, open_hospital
from ..storage import JsonRepository

ROLES = {
    "receptionist": ("Receptionist", "reception_home"),
    "doctor": ("Doctor", "doctor_home"),
    "nurse": ("Nurse", "nurse_home"),
    "admin": ("Administrator", "admin_staff"),
}


def create_app(data_file: Optional[str] = None, services: Optional[Services] = None) -> Flask:
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get("HPMS_SECRET", secrets.token_hex(16))

    if services is None:
        repository = JsonRepository(data_file or config.DATA_FILE)
        services = Services.build(open_hospital(repository), repository)
    app.extensions["hpms"] = services

    # --- helpers ------------------------------------------------------------------
    def svc() -> Services:
        return app.extensions["hpms"]

    def form(name: str, required: bool = True) -> Optional[str]:
        value = (request.form.get(name) or "").strip()
        if not value:
            if required:
                raise ValidationError(f"{name.replace('_', ' ').capitalize()} is required.")
            return None
        return value

    def slot_from_form(prefix: str = "") -> datetime:
        day = to_date(form(f"{prefix}date"), "Date")
        hour = form(f"{prefix}hour")
        if not hour.isdigit():
            raise ValidationError("Choose an hour.")
        return datetime.combine(day, time(int(hour)))

    def back(default: str = "home"):
        return redirect(request.referrer or url_for(default))

    def role_required(*roles):
        def decorator(view):
            @wraps(view)
            def wrapper(*args, **kwargs):
                if session.get("role") not in roles:
                    flash("Choose a role that can open that page.", "error")
                    return redirect(url_for("home"))
                return view(*args, **kwargs)
            return wrapper
        return decorator

    @app.before_request
    def load_user():
        g.role = session.get("role")
        g.staff = None
        if session.get("staff_id"):
            g.staff = svc().patients.hospital.find_staff(session["staff_id"])
            if g.staff is None:                       # removed by an administrator meanwhile
                session.clear()
                g.role = None

    @app.context_processor
    def inject():
        h = svc().patients.hospital
        return {
            "role": g.get("role"), "staff": g.get("staff"), "ROLES": ROLES,
            "patient_name": lambda pid: (p.name if (p := h.find_patient(pid)) else pid),
            "staff_name": lambda sid: (s.name if (s := h.find_staff(sid)) else sid),
            "status_of": h.patient_status,
            "money": lambda v: "-" if v is None else f"${v:,.2f}",
            "when": lambda v: "-" if v is None else v.strftime("%a %d %b %Y, %H:%M"),
            "label": lambda e: e.value.replace("_", " ").title(),
            "hours": range(config.OPEN_HOUR, config.CLOSE_HOUR),
            "today": svc().patients.today().isoformat(),
            "is_inpatient_bill": lambda b: isinstance(b, InpatientBill),
        }

    @app.errorhandler(HPMSError)
    def show_error(exc: HPMSError):
        flash(str(exc), "error")
        return back()

    # --- choose a role -----------------------------------------------------------------
    @app.get("/")
    def home():
        if g.role in ROLES:
            return redirect(url_for(ROLES[g.role][1]))
        s = svc().staff
        return render_template("home.html", doctors=s.list_staff(StaffRole.DOCTOR),
                               nurses=s.list_staff(StaffRole.NURSE))

    @app.post("/role")
    def choose_role():
        role = request.form.get("role")
        if role not in ROLES:
            raise ValidationError("Choose a role.")
        session.clear()
        if role in ("doctor", "nurse"):
            enum = StaffRole.DOCTOR if role == "doctor" else StaffRole.NURSE
            staff = svc().staff.identify(form("staff_id").upper(), enum)
            session["staff_id"] = staff.id
        session["role"] = role
        return redirect(url_for(ROLES[role][1]))

    @app.get("/switch")
    def switch_role():
        session.clear()
        return redirect(url_for("home"))

    # --- receptionist: patients ------------------------------------------------------------
    @app.get("/patients")
    @role_required("receptionist")
    def reception_home():
        term = request.args.get("q", "").strip()
        patients = svc().patients.search_patients(term) if term else svc().patients.list_all()
        return render_template("patients.html", patients=patients, q=term)

    @app.post("/patients")
    @role_required("receptionist")
    def register_patient():
        p = svc().patients.register_patient(form("name"), form("date_of_birth"), form("contact"),
                                            form("patient_id", required=False))
        flash(f"Registered {p.name} with patient ID {p.id}.", "success")
        return redirect(url_for("patient_detail", pid=p.id))

    @app.get("/patients/<pid>")
    @role_required("receptionist")
    def patient_detail(pid):
        s = svc()
        patient = s.patients.get(pid)
        return render_template("patient.html", p=patient, status=s.patients.status(patient.id),
                               appointments=s.appointments.appointments_for_patient(patient.id),
                               bills=s.billing.bills_for_patient(patient.id),
                               doctors=s.staff.list_staff(StaffRole.DOCTOR),
                               conflict=session.pop("conflict", None))

    @app.post("/patients/<pid>/update")
    @role_required("receptionist")
    def update_patient(pid):
        p = svc().patients.update_patient(pid, name=form("name", False), contact=form("contact", False))
        flash(f"Updated {p.name}.", "success")
        return redirect(url_for("patient_detail", pid=p.id))

    @app.post("/patients/<pid>/deactivate")
    @role_required("receptionist")
    def deactivate_patient(pid):
        p = svc().patients.deactivate_patient(pid)
        flash(f"{p.name} is now Inactive.", "success")
        return redirect(url_for("patient_detail", pid=p.id))

    # --- receptionist: appointments ----------------------------------------------------------
    @app.get("/appointments")
    @role_required("receptionist")
    def appointments_page():
        day = to_date(request.args.get("date") or svc().patients.today().isoformat())
        return render_template("appointments.html", day=day,
                               appointments=svc().reports.daily_appointments(day),
                               patients=[p for p in svc().patients.list_all() if p.is_active()],
                               doctors=svc().staff.list_staff(StaffRole.DOCTOR),
                               conflict=session.pop("conflict", None))

    @app.post("/appointments")
    @role_required("receptionist")
    def book_appointment():
        patient_id, doctor_id = form("patient_id").upper(), form("doctor_id").upper()
        slot = slot_from_form()
        try:
            a = svc().appointments.book(patient_id, doctor_id, slot)
        except ConflictError as exc:
            flash(str(exc), "error")
            session["conflict"] = {"patient_id": patient_id, "doctor_id": doctor_id,
                                   "date": slot.date().isoformat(),
                                   "free": [s.hour for s in exc.free_slots]}
            return back()
        flash(f"Booked {a.appointment_id}: {patient_name_of(a.patient_id)} with "
              f"{svc().patients.hospital.find_staff(a.doctor_id).name}, "
              f"{a.slot:%a %d %b %Y %H:%M}.", "success")
        return back()

    def patient_name_of(pid):
        p = svc().patients.hospital.find_patient(pid)
        return p.name if p else pid

    @app.post("/appointments/<aid>/cancel")
    @role_required("receptionist")
    def cancel_appointment(aid):
        a = svc().appointments.cancel(aid)
        flash(f"Appointment {a.appointment_id} cancelled. The slot is free again.", "success")
        return back()

    @app.post("/appointments/<aid>/reschedule")
    @role_required("receptionist")
    def reschedule_appointment(aid):
        try:
            new = svc().appointments.reschedule(aid, slot_from_form())
        except ConflictError as exc:
            free = ", ".join(f"{s:%H:%M}" for s in exc.free_slots) or "none"
            flash(f"{exc} The original appointment is unchanged. Free that day: {free}.", "error")
            return back()
        flash(f"Rescheduled to {new.slot:%a %d %b %Y %H:%M} (new ID {new.appointment_id}).",
              "success")
        return back()

    # --- receptionist: billing ------------------------------------------------------------------
    @app.get("/billing")
    @role_required("receptionist")
    def billing_page():
        s = svc()
        return render_template("billing.html", bills=s.patients.hospital.bills(),
                               pending=s.billing.discharged_unbilled_admissions(),
                               patients=s.patients.list_all())

    @app.post("/billing/outpatient")
    @role_required("receptionist")
    def outpatient_bill():
        b = svc().billing.generate_outpatient_bill(form("patient_id").upper(),
                                                   form("appointment_id", False),
                                                   form("pricing"))
        flash(f"Created outpatient bill {b.bill_id}.", "success")
        return redirect(url_for("bill_detail", bid=b.bill_id))

    @app.route("/billing/inpatient/<adm_id>", methods=["GET", "POST"])
    @role_required("receptionist")
    def inpatient_bill(adm_id):
        admission = svc().admissions.get_admission(adm_id)
        if request.method == "POST":
            descriptions = request.form.getlist("description")
            amounts = request.form.getlist("amount")
            charges = [(d.strip(), a.strip()) for d, a in zip(descriptions, amounts)
                       if d.strip() or a.strip()]
            for d, a in charges:
                if not d or not a:
                    raise ValidationError("Each treatment charge needs a description and an amount.")
            b = svc().billing.generate_inpatient_bill(admission.admission_id, charges, form("pricing"))
            flash(f"Created inpatient bill {b.bill_id}.", "success")
            return redirect(url_for("bill_detail", bid=b.bill_id))
        room = svc().patients.hospital.find_room(admission.room_number)
        return render_template("inpatient_bill.html", a=admission, room=room)

    @app.get("/bills/<bid>")
    @role_required("receptionist", "admin")
    def bill_detail(bid):
        return render_template("bill.html", b=svc().billing.get_bill(bid))

    @app.post("/bills/<bid>/pay")
    @role_required("receptionist")
    def pay_bill(bid):
        svc().billing.record_payment(bid, form("amount"))
        b = svc().billing.get_bill(bid)
        flash(f"Payment recorded. Balance ${b.get_balance():,.2f} "
              f"({b.status.value.replace('_', ' ').title()}).", "success")
        return redirect(url_for("bill_detail", bid=bid))

    # --- medical records (doctor and nurse) ------------------------------------------------------
    @app.get("/records")
    @role_required("doctor", "nurse")
    def open_record():
        pid = (request.args.get("patient_id") or "").strip().upper()
        if not pid:
            raise ValidationError("Enter a patient ID.")
        return redirect(url_for("record", pid=svc().patients.get(pid).id))

    @app.get("/records/<pid>")
    @role_required("doctor", "nurse")
    def record(pid):
        s = svc()
        patient = s.patients.get(pid)
        visits = []
        if g.role == "doctor":
            visits = [a for a in s.appointments.appointments_for_patient(patient.id)
                      if a.doctor_id == g.staff.id and a.status is not AppointmentStatus.CANCELLED]
        return render_template("record.html", p=patient, history=s.records.history(patient.id),
                               status=s.patients.status(patient.id), visits=visits)

    @app.post("/records/<pid>/diagnosis")
    @role_required("doctor")
    def add_diagnosis(pid):
        svc().records.record_diagnosis(g.staff.id, pid, form("description"),
                                       form("appointment_id", False))
        flash("Diagnosis added to the medical record.", "success")
        return redirect(url_for("record", pid=pid))

    @app.post("/records/<pid>/prescription")
    @role_required("doctor")
    def add_prescription(pid):
        svc().records.write_prescription(g.staff.id, pid, form("medication"), form("dosage"),
                                         form("instructions"), form("appointment_id", False))
        flash("Prescription added to the medical record.", "success")
        return redirect(url_for("record", pid=pid))

    # --- doctor ------------------------------------------------------------------------------------
    @app.get("/doctor")
    @role_required("doctor")
    def doctor_home():
        show = request.args.get("show", "day")
        day = to_date(request.args.get("date") or svc().patients.today().isoformat())
        appts = svc().appointments.appointments_for_doctor(g.staff.id, None if show == "all" else day)
        return render_template("doctor.html", appointments=appts, day=day, show=show)

    @app.post("/doctor/appointments/<aid>/complete")
    @role_required("doctor")
    def complete_appointment(aid):
        a = svc().appointments.complete(aid, g.staff.id)
        flash(f"Appointment {a.appointment_id} marked Completed.", "success")
        return back()

    # --- nurse --------------------------------------------------------------------------------------
    @app.get("/nurse")
    @role_required("nurse")
    def nurse_home():
        s = svc()
        return render_template("nurse.html", occupancy=s.reports.room_occupancy(),
                               available=s.admissions.available_rooms(),
                               patients=[p for p in s.patients.list_all()
                                         if s.patients.status(p.id) is PatientStatus.OUTPATIENT])

    @app.post("/nurse/admit")
    @role_required("nurse")
    def admit():
        a = svc().admissions.admit(form("patient_id").upper(), form("room_number"))
        flash(f"{patient_name_of(a.patient_id)} admitted to room {a.room_number}.", "success")
        return redirect(url_for("nurse_home"))

    @app.post("/nurse/discharge/<pid>")
    @role_required("nurse")
    def discharge(pid):
        a = svc().admissions.discharge(pid)
        flash(f"{patient_name_of(a.patient_id)} discharged from room {a.room_number} "
              f"({a.billable_days()} billable day(s)). Reception can now create the bill.", "success")
        return redirect(url_for("nurse_home"))

    @app.post("/nurse/rooms/<room>/status")
    @role_required("nurse")
    def room_status(room):
        r = svc().admissions.set_room_maintenance(room, form("status") == "maintenance")
        flash(f"Room {r.room_number} is now {r.status.value.title()}.", "success")
        return redirect(url_for("nurse_home"))

    # --- administrator ------------------------------------------------------------------------------
    @app.get("/admin/staff")
    @role_required("admin")
    def admin_staff():
        s = svc().staff
        return render_template("admin_staff.html", staff=s.list_staff(),
                               departments=s.list_departments(), Doctor=Doctor, Nurse=Nurse)

    @app.post("/admin/staff")
    @role_required("admin")
    def create_staff():
        role = StaffRole(form("role"))
        m = svc().staff.create_staff(role, form("name"), form("date_of_birth"), form("contact"),
                                     form("department_id"), form("shift"),
                                     specialty=form("specialty") if role is StaffRole.DOCTOR else None,
                                     ward=form("ward") if role is StaffRole.NURSE else None)
        flash(f"Created {m.get_role().value.title()} {m.name} with ID {m.id}.", "success")
        return redirect(url_for("admin_staff"))

    @app.post("/admin/staff/<sid>/update")
    @role_required("admin")
    def update_staff(sid):
        m = svc().staff.update_staff(sid, name=form("name", False), contact=form("contact", False),
                                     shift=form("shift", False),
                                     department_id=form("department_id", False),
                                     specialty=form("specialty", False), ward=form("ward", False))
        flash(f"Updated {m.id}.", "success")
        return redirect(url_for("admin_staff"))

    @app.post("/admin/staff/<sid>/remove")
    @role_required("admin")
    def remove_staff(sid):
        svc().staff.remove_staff(sid)
        flash(f"Removed {sid}.", "success")
        return redirect(url_for("admin_staff"))

    @app.get("/admin/departments")
    @role_required("admin")
    def admin_departments():
        return render_template("admin_departments.html", departments=svc().staff.list_departments())

    @app.post("/admin/departments")
    @role_required("admin")
    def add_department():
        d = svc().staff.add_department(form("name"))
        flash(f"Created department {d.department_id} {d.name}.", "success")
        return redirect(url_for("admin_departments"))

    @app.post("/admin/departments/<dep_id>/rename")
    @role_required("admin")
    def rename_department(dep_id):
        svc().staff.rename_department(dep_id, form("name"))
        flash("Department renamed.", "success")
        return redirect(url_for("admin_departments"))

    @app.post("/admin/departments/<dep_id>/remove")
    @role_required("admin")
    def remove_department(dep_id):
        svc().staff.remove_department(dep_id)
        flash(f"Removed department {dep_id}.", "success")
        return redirect(url_for("admin_departments"))

    @app.get("/admin/rooms")
    @role_required("admin")
    def admin_rooms():
        return render_template("admin_rooms.html", occupancy=svc().reports.room_occupancy())

    @app.post("/admin/rooms")
    @role_required("admin")
    def add_room():
        r = svc().staff.add_room(form("room_number"), form("room_type"), form("daily_rate"))
        flash(f"Added room {r.room_number}.", "success")
        return redirect(url_for("admin_rooms"))

    @app.post("/admin/rooms/<room>/update")
    @role_required("admin")
    def update_room(room):
        svc().staff.update_room(room, form("room_type", False), form("daily_rate", False))
        flash(f"Updated room {room}.", "success")
        return redirect(url_for("admin_rooms"))

    @app.post("/admin/rooms/<room>/remove")
    @role_required("admin")
    def remove_room(room):
        svc().staff.remove_room(room)
        flash(f"Removed room {room}.", "success")
        return redirect(url_for("admin_rooms"))

    @app.get("/admin/reports")
    @role_required("admin")
    def admin_reports():
        s = svc()
        day = to_date(request.args.get("date") or s.patients.today().isoformat())
        doctor_id = (request.args.get("doctor_id") or "").upper()
        by_doctor = s.reports.patients_by_doctor(doctor_id) if doctor_id else None
        return render_template("admin_reports.html", unpaid=s.reports.unpaid_bills(),
                               outstanding=s.reports.total_outstanding(),
                               occupancy=s.reports.room_occupancy(), day=day,
                               daily=s.reports.daily_appointments(day),
                               doctors=s.staff.list_staff(StaffRole.DOCTOR),
                               doctor_id=doctor_id, by_doctor=by_doctor)

    return app
