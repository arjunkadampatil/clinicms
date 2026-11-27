import random
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from faker import Faker

from appointments.models import Appointment, DoctorAvailability
from billing.models import Invoice, InvoiceItem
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
            staff, doctors, patients = self._users(opts["patients"])
            windows = self._availability(doctors)
            count = self._appointments(doctors, patients, medicines, windows, opts["days_back"], opts["days_ahead"])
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
        created = Medicine.objects.bulk_create(
            Medicine(name=name, strength=strength, form=form, unit_price=Decimal(price))
            for name, strength, form, price in MEDICINES
        )
        return {m.name: m for m in created}

    def _user(self, username, role, first, last, **extra):
        return User(
            username=username,
            role=role,
            first_name=first,
            last_name=last,
            email=f"{username.replace('.', '')}@example.com",
            phone=f"+91 9{self.rng.randint(100000000, 999999999)}",
            password=self.password_hash,
            is_staff=role == Role.ADMIN,
            **extra,
        )

    def _users(self, patient_count):
        staff = [
            self._user("admin", Role.ADMIN, "Meera", "Kapoor", is_superuser=True),
            self._user("reception", Role.RECEPTIONIST, "Kavya", "Reddy"),
        ]
        doctors = [
            self._user(username, Role.DOCTOR, first, last, specialization=spec, consultation_fee=fee)
            for username, first, last, spec, fee, _, _ in DOCTORS
        ]
        patients = [
            self._user(
                "patient",
                Role.PATIENT,
                "Rahul",
                "Verma",
                date_of_birth=datetime(1996, 4, 18).date(),
                gender=User.Gender.MALE,
                blood_group="B+",
                address="44 Gomti Nagar, Lucknow",
            )
        ]
        for i in range(patient_count):
            gender = self.rng.choice([User.Gender.MALE, User.Gender.FEMALE])
            first = self.fake.first_name_male() if gender == User.Gender.MALE else self.fake.first_name_female()
            last = self.fake.last_name()
            patients.append(
                self._user(
                    f"{first}.{last}{i}".lower().replace(" ", ""),
                    Role.PATIENT,
                    first,
                    last,
                    date_of_birth=self.fake.date_of_birth(minimum_age=2, maximum_age=80),
                    gender=gender,
                    blood_group=self.rng.choice(["A+", "B+", "O+", "AB+", "A-", "B-", "O-"]),
                    address=self.fake.street_address() + ", Lucknow",
                )
            )
        joined_start = timezone.now() - timedelta(days=180)
        for patient in patients:
            patient.date_joined = joined_start + timedelta(days=self.rng.randint(0, 175))

        everyone = User.objects.bulk_create(staff + doctors + patients)
        groups = {g.name: g.pk for g in Group.objects.filter(name__in=Role.values)}
        for group in Group.objects.bulk_create([Group(name=r) for r in Role.values if r not in groups]):
            groups[group.name] = group.pk
        User.groups.through.objects.bulk_create(
            User.groups.through(user_id=u.pk, group_id=groups[u.role]) for u in everyone
        )
        for doctor, spec in zip(doctors, DOCTORS, strict=True):
            doctor.seed_meds, doctor.seed_diagnoses = spec[5], spec[6]
        return staff, doctors, patients

    def _availability(self, doctors):
        rows = []
        for doctor in doctors:
            for weekday in range(6):
                rows.append(
                    DoctorAvailability(doctor=doctor, weekday=weekday, start_time=time(9, 30), end_time=time(13, 30))
                )
                if weekday < 5:
                    rows.append(
                        DoctorAvailability(
                            doctor=doctor, weekday=weekday, start_time=time(17, 0), end_time=time(19, 30)
                        )
                    )
        windows = {}
        for w in DoctorAvailability.objects.bulk_create(rows):
            windows.setdefault((w.doctor_id, w.weekday), []).append(w)
        return windows

    def _slots(self, doctor, day, windows):
        for window in windows.get((doctor.pk, day.weekday()), []):
            start = timezone.make_aware(datetime.combine(day, window.start_time))
            end = timezone.make_aware(datetime.combine(day, window.end_time))
            step = timedelta(minutes=window.slot_minutes)
            while start + step <= end:
                yield start, start + step
                start += step

    def _appointments(self, doctors, patients, medicines, windows, days_back, days_ahead):
        """Plan every appointment in memory, then write everything with a handful of bulk inserts."""
        now = timezone.now()
        today = timezone.localdate()
        demo_doctor, demo_patient = doctors[0], patients[0]
        taken = set()  # (doctor pk, start) of non-cancelled visits
        busy = set()  # (patient pk, start)
        plan = []

        def add(doctor, patient, start, end, status):
            busy.add((patient.pk, start))
            if status != Status.CANCELLED:
                taken.add((doctor.pk, start))
            plan.append(self._build(doctor, patient, start, end, status))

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
                    add(doctor, patient, start, end, self._status_for(start, end, now))

        # Guarantee the demo patient has an upcoming visit and some history to look at.
        mine = [a for a in plan if a.patient is demo_patient]
        wants = []
        if not any(a.status == Status.BOOKED and a.start > now for a in mine):
            wants.append((range(3, 10), Status.BOOKED))
        completed = sum(a.status == Status.COMPLETED for a in mine)
        wants += [(range(-45, -2), Status.COMPLETED)] * max(0, 3 - completed)
        for offsets, status in wants:
            offsets = list(offsets)
            self.rng.shuffle(offsets)
            free = (
                (s, e)
                for o in offsets
                for s, e in self._slots(demo_doctor, today + timedelta(days=o), windows)
                if (demo_doctor.pk, s) not in taken and (demo_patient.pk, s) not in busy
            )
            slot = next(free, None)
            if slot:
                add(demo_doctor, demo_patient, *slot, status)

        appointments = Appointment.objects.bulk_create(plan)
        self._consultations([a for a in appointments if a.status == Status.COMPLETED], demo_patient, medicines)
        return len(appointments)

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

    def _build(self, doctor, patient, start, end, status):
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
        return appointment

    def _consultations(self, completed, demo_patient, medicines):
        """Prescriptions, invoices and payments for completed visits (same lines as billing.services)."""
        completed.sort(key=lambda a: a.completed_at)
        prescriptions = Prescription.objects.bulk_create(
            Prescription(
                appointment=a,
                diagnosis=self.rng.choice(a.doctor.seed_diagnoses),
                advice=self.rng.choice(
                    ["Plenty of fluids and rest.", "Review if symptoms persist.", "Light diet for 3 days.", ""]
                ),
                follow_up_in_days=self.rng.choice([None, 7, 14, 30]),
            )
            for a in completed
        )
        items_by_appointment = {}
        for rx, a in zip(prescriptions, completed, strict=True):
            meds = a.doctor.seed_meds
            for name in self.rng.sample(meds, k=self.rng.randint(1, min(3, len(meds)))):
                days = self.rng.choice([3, 5, 7, 10])
                medicine = medicines[name]
                items_by_appointment.setdefault(a.pk, []).append(
                    PrescriptionItem(
                        prescription=rx,
                        medicine=medicine,
                        frequency=self.rng.choice(PrescriptionItem.Frequency.values),
                        duration_days=days,
                        quantity=days * 2,
                        instructions=self.rng.choice(["After food", "Before food", ""]),
                        unit_price=medicine.unit_price,
                    )
                )
        PrescriptionItem.objects.bulk_create(item for items in items_by_appointment.values() for item in items)

        recent_cutoff = timezone.now() - timedelta(days=2)
        sequence = {}
        invoices = []
        for a in completed:
            month = timezone.localtime(a.completed_at).strftime("%Y%m")
            sequence[month] = sequence.get(month, 0) + 1
            invoice = Invoice(appointment=a, number=f"INV-{month}-{sequence[month]:04d}", issued_at=a.completed_at)
            if not (a.end > recent_cutoff and self.rng.random() < 0.5) and self.rng.random() < 0.96:
                invoice.status = Invoice.Status.PAID
                invoice.payment_method = self.rng.choices(Invoice.PaymentMethod.values, weights=[3, 6, 2])[0]
                invoice.paid_at = a.end + timedelta(minutes=self.rng.randint(5, 25))
            invoices.append(invoice)
        demo_invoices = [i for i in invoices if i.appointment.patient is demo_patient]
        if demo_invoices and all(i.status == Invoice.Status.PAID for i in demo_invoices):
            last = demo_invoices[-1]
            last.status, last.payment_method, last.paid_at = Invoice.Status.UNPAID, "", None
        invoices = Invoice.objects.bulk_create(invoices)

        lines = []
        for invoice in invoices:
            a = invoice.appointment
            lines.append(
                InvoiceItem(
                    invoice=invoice,
                    kind=InvoiceItem.Kind.CONSULTATION,
                    description=f"{a.get_appointment_type_display()} — {a.doctor}",
                    quantity=1,
                    unit_price=a.doctor.consultation_fee,
                )
            )
            for item in items_by_appointment.get(a.pk, []):
                lines.append(
                    InvoiceItem(
                        invoice=invoice,
                        kind=InvoiceItem.Kind.MEDICINE,
                        description=str(item.medicine),
                        quantity=item.quantity,
                        unit_price=item.unit_price,
                    )
                )
        InvoiceItem.objects.bulk_create(lines)
