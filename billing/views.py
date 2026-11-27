from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from core.pdf import render_pdf
from users.models import Role
from users.permissions import front_desk_required, has_role

from .forms import PaymentForm
from .models import Invoice
from .services import mark_paid


def visible_invoices(user):
    qs = Invoice.objects.select_related("appointment__patient", "appointment__doctor").prefetch_related("items")
    if has_role(user, Role.ADMIN, Role.RECEPTIONIST):
        return qs
    if has_role(user, Role.DOCTOR):
        return qs.filter(appointment__doctor=user)
    return qs.filter(appointment__patient=user)


@login_required
def invoice_list(request):
    qs = visible_invoices(request.user)
    query = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    if query:
        qs = qs.filter(
            Q(number__icontains=query)
            | Q(appointment__patient__first_name__icontains=query)
            | Q(appointment__patient__last_name__icontains=query)
        )
    if status in Invoice.Status.values:
        qs = qs.filter(status=status)
    page = Paginator(qs, 15).get_page(request.GET.get("page"))
    return render(
        request,
        "billing/list.html",
        {"page": page, "query": query, "status": status, "statuses": Invoice.Status.choices},
    )


@login_required
def invoice_detail(request, pk):
    invoice = get_object_or_404(visible_invoices(request.user), pk=pk)
    can_collect = has_role(request.user, Role.ADMIN, Role.RECEPTIONIST) and invoice.status == Invoice.Status.UNPAID
    return render(
        request,
        "billing/detail.html",
        {"invoice": invoice, "form": PaymentForm() if can_collect else None},
    )


@require_POST
@front_desk_required
def invoice_pay(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk, status=Invoice.Status.UNPAID)
    form = PaymentForm(request.POST)
    if form.is_valid():
        discount = form.cleaned_data["discount"] or 0
        if discount > invoice.subtotal:
            messages.error(request, "Discount cannot exceed the invoice subtotal.")
            return redirect("billing:detail", pk=pk)
        invoice.discount = discount
        invoice.save(update_fields=["discount"])
        mark_paid(invoice, form.cleaned_data["payment_method"])
        messages.success(request, f"{invoice.number} marked as paid.")
    else:
        messages.error(request, "Please choose a payment method.")
    return redirect("billing:detail", pk=pk)


@login_required
def invoice_pdf(request, pk):
    invoice = get_object_or_404(visible_invoices(request.user), pk=pk)
    return render_pdf(
        "pdf/invoice.html",
        {"invoice": invoice, "a": invoice.appointment, "clinic": settings.CLINIC},
        f"{invoice.number}.pdf",
        inline=request.GET.get("download") != "1",
    )
