import random
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from faker import Faker

from appointments.models import Appointment, DoctorAvailability
from billing.models import Invoice
from billing.services import generate_invoice, mark_paid
from prescriptions.models import Medicine, Prescription, PrescriptionItem
from users.models import Role, User

DEMO_PASSWORD = "Demo@1234"
Status = Appointment.Status

MEDICINES = [
    ("Paracetamol", "500 mg", "Tablet", "2.00"),
    ("Ibuprofen", "400 mg", "Tablet", "3.00"),
    ("Amoxicillin", "500 mg", "Capsule", "8.00"),
    ("Azithromycin", "500 mg", "Tablet", "25.00"),
    ("Cetirizine", "10 mg", "Tablet", "3.00"),
    ("Levocetirizine", "5 mg", "Tablet", "4.00"),
    ("Montelukast", "10 mg", "Tablet", "12.00"),
    ("Pantoprazole", "40 mg", "Tablet", "6.00"),
    ("Omeprazole", "20 mg", "Capsule", "4.00"),
    ("Domperidone", "10 mg", "Tablet", "3.00"),
    ("Ondansetron", "4 mg", "Tablet", "5.00"),
    ("Metformin", "500 mg", "Tablet", "3.00"),
    ("Amlodipine", "5 mg", "Tablet", "4.00"),
    ("Losartan", "50 mg", "Tablet", "6.00"),
    ("Atorvastatin", "10 mg", "Tablet", "7.00"),
    ("Vitamin D3", "60000 IU", "Capsule", "30.00"),
    ("Calcium + D3", "500 mg", "Tablet", "6.00"),
    ("Iron + Folic Acid", "100 mg", "Tablet", "2.00"),
    ("Multivitamin", "", "Tablet", "5.00"),
    ("ORS", "21 g", "Sachet", "20.00"),
    ("Dextromethorphan syrup", "100 ml", "Syrup", "95.00"),
    ("Salbutamol inhaler", "100 mcg", "Inhaler", "160.00"),
    ("Diclofenac gel", "30 g", "Gel", "85.00"),
    ("Mupirocin ointment", "5 g", "Ointment", "110.00"),
    ("Clotrimazole cream", "15 g", "Cream", "70.00"),
]

DOCTORS = [
    # username, first, last, specialization, fee, medicines-by-name, diagnoses
    (
        "doctor",
        "Ananya",
        "Sharma",
        "General Physician",
        500,
        ["Paracetamol", "Cetirizine", "Pantoprazole", "Azithromycin", "ORS", "Dextromethorphan syrup", "Multivitamin"],
        [
            "Viral fever",
            "Acute gastritis",
            "Upper respiratory tract infection",
            "Allergic rhinitis",
            "Acute gastroenteritis",
        ],
    ),
    (
        "dr.mehta",
        "Rohan",
        "Mehta",
        "Cardiologist",
        900,
        ["Amlodipine", "Losartan", "Atorvastatin", "Pantoprazole"],
        ["Essential hypertension", "Dyslipidaemia", "Stable angina — review", "Palpitations, evaluated"],
    ),
    (
        "dr.nair",
        "Priya",
        "Nair",
        "Pediatrician",
        600,
        ["Paracetamol", "Amoxicillin", "ORS", "Cetirizine", "Multivitamin", "Iron + Folic Acid"],
        ["Acute otitis media", "Viral fever", "Routine growth check", "Mild dehydration", "Seasonal allergy"],
    ),
    (
        "dr.singh",
        "Vikram",
        "Singh",
        "Orthopedics",
        800,
        ["Ibuprofen", "Diclofenac gel", "Calcium + D3", "Vitamin D3", "Pantoprazole"],
        ["Lower back pain", "Knee osteoarthritis", "Ankle sprain", "Vitamin D deficiency", "Frozen shoulder"],
    ),
    (
        "dr.iyer",
        "Sneha",
        "Iyer",
        "Dermatologist",
        700,
        ["Levocetirizine", "Mupirocin ointment", "Clotrimazole cream", "Montelukast", "Multivitamin"],
        ["Contact dermatitis", "Tinea corporis", "Acne vulgaris", "Urticaria", "Impetigo"],
    ),
]

REASONS = [
    "Fever and body ache for 3 days",
    "Follow-up on last visit",
    "Persistent cough",
    "Routine check-up",
    "Joint pain",
    "Skin rash",
    "Stomach pain after meals",
    "Headache and fatigue",
    "Blood pressure review",
    "Child vaccination query",
]


class Command(BaseCommand):
    help = "Load demo users and ~2 months of realistic clinic activity."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete existing demo data first.")
        parser.add_argument("--patients", type=int, default=60)
        parser.add_argument("--days-back", type=int, default=60)
        parser.add_argument("--days-ahead", type=int, default=14)
        parser.add_argument("--seed", type=int, default=42)

    def handle(self, *args, **opts):
        if User.objects.filter(username="doctor").exists() and not opts["reset"]:
            self.stdout.write("Demo data already present; use --reset to rebuild.")
            return
        self.password_hash = make_password(DEMO_PASSWORD)
        self.rng = random.Random(opts["seed"])
        self.fake = Faker("en_IN")
        Faker.seed(opts["seed"])
        with transaction.atomic():
            if opts["reset"]:
                self._reset()
            medicines = self._medicines()
            staff = self._staff()
            doctors = self._doctors()
            patients = self._patients(opts["patients"])
            count = self._appointments(doctors, patients, medicines, opts["days_back"], opts["days_ahead"])
        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {len(doctors)} doctors, {len(staff)} staff, {len(patients)} patients, "
                f"{len(medicines)} medicines and {count} appointments. Password for demo logins: {DEMO_PASSWORD}"
            )
        )

    def _reset(self):
        Invoice.objects.all().delete()
        Prescription.objects.all().delete()
        Appointment.objects.all().delete()
        DoctorAvailability.objects.all().delete()
        Medicine.objects.all().delete()
        User.objects.all().delete()

    def _medicines(self):
        return {
            name: Medicine.objects.create(name=name, strength=strength, form=form, unit_price=Decimal(price))
            for name, strength, form, price in MEDICINES
        }

    def _user(self, username, role, first, last, **extra):
        user = User(
            username=username,
            role=role,
            first_name=first,
            last_name=last,
            email=f"{username.replace('.', '')}@example.com",
            phone=f"+91 9{self.rng.randint(100000000, 999999999)}",
            **extra,
        )
        user.password = self.password_hash
        user.save()
        return user

    def _staff(self):
        admin = self._user("admin", Role.ADMIN, "Meera", "Kapoor", is_superuser=True, is_staff=True)
        reception = self._user("reception", Role.RECEPTIONIST, "Kavya", "Reddy")
        return [admin, reception]

    def _doctors(self):
        doctors = []
        for username, first, last, spec, fee, meds, diagnoses in DOCTORS:
            doctor = self._user(username, Role.DOCTOR, first, last, specialization=spec, consultation_fee=fee)
            doctor.seed_meds, doctor.seed_diagnoses = meds, diagnoses
            for weekday in range(6):
                DoctorAvailability.objects.create(
                    doctor=doctor, weekday=weekday, start_time=time(9, 30), end_time=time(13, 30)
                )
                if weekday < 5:
                    DoctorAvailability.objects.create(
                        doctor=doctor, weekday=weekday, start_time=time(17, 0), end_time=time(19, 30)
                    )
            doctors.append(doctor)
        return doctors

    def _patients(self, count):
        demo = self._user(
            "patient",
            Role.PATIENT,
            "Rahul",
            "Verma",
            date_of_birth=datetime(1996, 4, 18).date(),
            gender=User.Gender.MALE,
            blood_group="B+",
            address="44 Gomti Nagar, Lucknow",
        )
        patients = [demo]
        for i in range(count):
            gender = self.rng.choice([User.Gender.MALE, User.Gender.FEMALE])
            first = self.fake.first_name_male() if gender == User.Gender.MALE else self.fake.first_name_female()
            last = self.fake.last_name()
            patient = self._user(
                f"{first}.{last}{i}".lower().replace(" ", ""),
                Role.PATIENT,
                first,
                last,
                date_of_birth=self.fake.date_of_birth(minimum_age=2, maximum_age=80),
                gender=gender,
                blood_group=self.rng.choice(["A+", "B+", "O+", "AB+", "A-", "B-", "O-"]),
                address=self.fake.street_address() + ", Lucknow",
            )
            patients.append(patient)
        joined_start = timezone.now() - timedelta(days=180)
        for patient in patients:
            patient.date_joined = joined_start + timedelta(days=self.rng.randint(0, 175))
        User.objects.bulk_update(patients, ["date_joined"])
        return patients

    def _slots(self, doctor, day, windows):
        for window in windows.get((doctor.pk, day.weekday()), []):
            start = timezone.make_aware(datetime.combine(day, window.start_time))
            end = timezone.make_aware(datetime.combine(day, window.end_time))
            step = timedelta(minutes=window.slot_minutes)
            while start + step <= end:
                yield start, start + step
                start += step

    def _appointments(self, doctors, patients, medicines, days_back, days_ahead):
        now = timezone.now()
        today = timezone.localdate()
        windows = {}
        for w in DoctorAvailability.objects.all():
            windows.setdefault((w.doctor_id, w.weekday), []).append(w)

        demo_doctor, demo_patient = doctors[0], patients[0]
        busy = set()
        created = 0
        for offset in range(-days_back, days_ahead + 1):
            day = today + timedelta(days=offset)
            for doctor in doctors:
                fill = 0.75 if doctor is demo_doctor and offset == 0 else self.rng.uniform(0.35, 0.6)
                for start, end in self._slots(doctor, day, windows):
                    if self.rng.random() > fill:
                        continue
                    patient = self._pick_patient(patients, demo_patient, doctor, demo_doctor)
                    if (patient.pk, start) in busy:
                        continue
                    busy.add((patient.pk, start))
                    status = self._status_for(start, end, now)
                    self._create(doctor, patient, start, end, status, medicines)
                    created += 1
        self._ensure_demo_patient_story(demo_doctor, demo_patient, medicines, windows, busy, now)
        return created

    def _pick_patient(self, patients, demo_patient, doctor, demo_doctor):
        if doctor is demo_doctor and self.rng.random() < 0.04:
            return demo_patient
        return self.rng.choice(patients[1:])

    def _status_for(self, start, end, now):
        if end <= now - timedelta(hours=1):
            return Status.CANCELLED if self.rng.random() < 0.08 else Status.COMPLETED
        if start <= now + timedelta(minutes=30):
            return Status.CHECKED_IN
        return Status.CANCELLED if self.rng.random() < 0.06 else Status.BOOKED

    def _create(self, doctor, patient, start, end, status, medicines):
        appointment = Appointment(
            doctor=doctor,
            patient=patient,
            start=start,
            end=end,
            status=status,
            appointment_type=self.rng.choices(Appointment.Type.values, weights=[6, 3, 1])[0],
            reason=self.rng.choice(REASONS),
            booked_by=patient,
        )
        if status in (Status.CHECKED_IN, Status.COMPLETED):
            appointment.checked_in_at = start - timedelta(minutes=self.rng.randint(5, 20))
        if status == Status.CANCELLED:
            appointment.cancelled_at = start - timedelta(hours=self.rng.randint(2, 48))
        if status == Status.COMPLETED:
            appointment.completed_at = end
            appointment.notes = "Vitals stable. Advised as below."
        appointment.save()
        if status == Status.COMPLETED:
            self._consult(appointment, medicines)
        return appointment

    def _consult(self, appointment, medicines):
        doctor = appointment.doctor
        prescription = Prescription.objects.create(
            appointment=appointment,
            diagnosis=self.rng.choice(doctor.seed_diagnoses),
            advice=self.rng.choice(
                ["Plenty of fluids and rest.", "Review if symptoms persist.", "Light diet for 3 days.", ""]
            ),
            follow_up_in_days=self.rng.choice([None, 7, 14, 30]),
        )
        for name in self.rng.sample(doctor.seed_meds, k=self.rng.randint(1, min(3, len(doctor.seed_meds)))):
            days = self.rng.choice([3, 5, 7, 10])
            PrescriptionItem.objects.create(
                prescription=prescription,
                medicine=medicines[name],
                frequency=self.rng.choice(PrescriptionItem.Frequency.values),
                duration_days=days,
                quantity=days * 2,
                instructions=self.rng.choice(["After food", "Before food", ""]),
            )
        invoice = generate_invoice(appointment, issued_at=appointment.completed_at)
        recent = appointment.end > timezone.now() - timedelta(days=2)
        if not (recent and self.rng.random() < 0.5) and self.rng.random() < 0.96:
            mark_paid(
                invoice,
                self.rng.choices(Invoice.PaymentMethod.values, weights=[3, 6, 2])[0],
                when=appointment.end + timedelta(minutes=self.rng.randint(5, 25)),
            )

    def _ensure_demo_patient_story(self, doctor, patient, medicines, windows, busy, now):
        """Guarantee the demo patient sees an upcoming visit, past prescriptions and an unpaid invoice."""
        mine = Appointment.objects.filter(patient=patient)
        if not mine.filter(status=Status.BOOKED, start__gt=now).exists():
            self._first_free(doctor, patient, windows, busy, range(3, 10), Status.BOOKED, medicines)
        completed = mine.filter(status=Status.COMPLETED).count()
        for _ in range(max(0, 3 - completed)):
            self._first_free(doctor, patient, windows, busy, range(-45, -2), Status.COMPLETED, medicines)
        last = mine.filter(status=Status.COMPLETED).order_by("-start").first()
        if last and not mine.filter(invoice__status=Invoice.Status.UNPAID).exists():
            last.invoice.status, last.invoice.paid_at, last.invoice.payment_method = Invoice.Status.UNPAID, None, ""
            last.invoice.save()

    def _first_free(self, doctor, patient, windows, busy, offsets, status, medicines):
        today = timezone.localdate()
        taken = set(
            Appointment.objects.filter(doctor=doctor).exclude(status=Status.CANCELLED).values_list("start", flat=True)
        )
        offsets = list(offsets)
        self.rng.shuffle(offsets)
        for offset in offsets:
            for start, end in self._slots(doctor, today + timedelta(days=offset), windows):
                if start not in taken and (patient.pk, start) not in busy:
                    busy.add((patient.pk, start))
                    return self._create(doctor, patient, start, end, status, medicines)
        return None
