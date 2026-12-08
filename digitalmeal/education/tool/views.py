from ddm.datadonation.models import DataDonation, DonationBlueprint
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import NoReverseMatch, reverse, reverse_lazy
from django.views.generic import DetailView, ListView, TemplateView
from django.views.generic.edit import CreateView, UpdateView

from digitalmeal.education.tool.forms import ClassroomCreateForm, ClassroomModuleForm
from digitalmeal.education.tool.models import BaseModule, Classroom, Teacher


class OwnershipRequiredMixin:
    """
    Mixin to only allow access to objects that are owned by the current user.
    Superuser can access any object.
    """

    def dispatch(self, request, *args, **kwargs):
        classroom_id = self.kwargs.get("url_id", None)
        if classroom_id is None:
            raise Http404()

        classroom = get_object_or_404(Classroom, url_id=classroom_id)

        if classroom.owner == request.user or request.user.is_superuser:
            return super().dispatch(request, *args, **kwargs)

        raise PermissionDenied()


class ProfileView(LoginRequiredMixin, TemplateView):
    template_name = "tool/profile.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context["teacher"] = Teacher.objects.filter(user=user).first()
        return context


class ToolMainPage(LoginRequiredMixin, ListView):
    """Show overview for a specific user."""

    model = Classroom
    template_name = "tool/main_page.html"

    def get_queryset(self):
        return Classroom.objects.filter(owner=self.request.user)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["active_classes"] = [c for c in context["object_list"] if c.is_active]
        context["archived_classes"] = [
            c for c in context["object_list"] if not c.is_active
        ]
        return context


class ClassroomDetail(OwnershipRequiredMixin, LoginRequiredMixin, DetailView):
    """Display participation overview statistics for a classroom."""

    model = Classroom
    lookup_field = "url_id"
    slug_field = "url_id"
    slug_url_kwarg = "url_id"
    template_name = "tool/class/detail.html"

    def dispatch(self, request, *args, **kwargs):
        obj = self.get_object()
        if not obj.base_module:
            return redirect(
                reverse_lazy("class_assign_module", kwargs={"url_id": obj.url_id})
            )

        if not obj.is_active:
            return redirect(
                reverse_lazy("class_expired", kwargs={"url_id": obj.url_id})
            )

        return super().dispatch(request, *args, **kwargs)

    def get_participation_url(self):
        """
        Constructs the participation url by adding (a) the id of the test class
        defined in the base module and (b) the identifiers of the chose
        submodule(s) as URL parameters.

        Returns:
            str: The participation url.
        """
        participation_url = self.object.base_module.ddm_path
        participation_url += f"?class={self.object.url_id}"
        for sub_module in self.object.sub_modules.all():
            participation_url += f"&{sub_module.url_parameter}=1"
        return participation_url

    def get_test_participation_url(self):
        """
        Constructs the test participation url by adding (a) the id of the test
        class defined in the base module and (b) the identifiers of the chosen
        submodule(s) as URL parameters.

        Returns:
            str: The test participation url.
        """
        participation_url = self.object.base_module.ddm_path
        participation_url += f"?class={self.object.base_module.test_class_url_id}"
        for sub_module in self.object.sub_modules.all():
            participation_url += f"&{sub_module.url_parameter}=1"
        return participation_url

    def get_report_view_name(self):
        return self.object.base_module.report_prefix + "_class_report"

    def get_example_report_url(self):
        view_name = self.object.base_module.report_prefix + "_example_report"
        try:
            url = reverse(view_name)
        except NoReverseMatch:
            url = None
        return url

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(self.get_overview_data())
        context["base_module"] = self.object.base_module
        context["sub_modules"] = self.object.sub_modules.all()
        context["test_participation_url"] = self.get_test_participation_url()
        context["participation_url"] = self.get_participation_url()
        context["report_view_name"] = self.get_report_view_name()
        context["example_report_url"] = self.get_example_report_url()
        return context

    def get_overview_data(self):
        """
        Returns a dictionary holding information on how many participants
        have taken part in a data donation project for the given classroom.
        """
        participants = self.object.get_classroom_participants()

        if not participants.exists():
            return {}

        # Compute basic participation statistics.
        participant_ids = participants.values_list("id", flat=True)
        n_started = len(participants)
        n_finished = len(participants.filter(completed=True))

        # Compute donation statistics.
        donation_project = self.object.get_related_donation_project()
        n_donations = {}
        donation_dates = []
        blueprints = DonationBlueprint.objects.filter(project=donation_project)
        for blueprint in blueprints:
            blueprint_donations = blueprint.datadonation_set.filter(
                participant__pk__in=participant_ids,
                data_extraction_state=DataDonation.DataExtractionState.DATA_EXTRACTED,
            ).defer("data")

            n_donations[blueprint.name] = len(blueprint_donations)
            donation_dates.extend(
                blueprint_donations.values_list("time_submitted", flat=True)
            )

        data = {
            "n_donations": n_donations,
            "n_not_finished": (n_started - n_finished),
            "n_finished": n_finished,
            "donation_dates": [
                d.strftime("%Y-%m-%dT%H:%M:%S.%fZ") for d in list(set(donation_dates))
            ],
        }
        return data


class ClassroomCreate(LoginRequiredMixin, CreateView):
    """Register a new classroom."""

    model = Classroom
    template_name = "tool/class/create.html"
    form_class = ClassroomCreateForm

    def form_valid(self, form):
        form.instance.owner = self.request.user
        return super().form_valid(form)

    def get_success_url(self):
        return reverse_lazy(
            "class_assign_module", kwargs={"url_id": self.object.url_id}
        )


class ClassroomAssignModule(LoginRequiredMixin, UpdateView):
    """Assign a module to a classroom."""

    model = Classroom
    lookup_field = "url_id"
    slug_field = "url_id"
    slug_url_kwarg = "url_id"
    template_name = "tool/class/assign_module.html"
    form_class = ClassroomModuleForm

    def dispatch(self, request, *args, **kwargs):
        # If classroom has module already assigned, redirect to overview
        obj = self.get_object()
        if obj.base_module:
            return redirect(reverse_lazy("class_detail", kwargs={"url_id": obj.url_id}))
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        form.instance.owner = self.request.user
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        active_base_modules = BaseModule.objects.filter(active=True)
        context["active_base_modules"] = active_base_modules
        return context


class ClassroomExpired(LoginRequiredMixin, OwnershipRequiredMixin, TemplateView):
    template_name = "tool/class/expired.html"


class ClassroomDoesNotExist(LoginRequiredMixin, TemplateView):
    template_name = "tool/class/does_not_exist.html"


class TeacherEdit(LoginRequiredMixin, UpdateView):
    """Edit teacher account details."""

    model = Teacher
    fields = []
    template_name = "website/form.html"

    def dispatch(self, request, *args, **kwargs):
        """Make sure users can only edit their own profile."""
        teacher_id = self.kwargs.get("id", None)
        if teacher_id is None:
            raise Http404()

        teacher = get_object_or_404(Teacher, user=request.user)

        if teacher.user == request.user or request.user.is_superuser:
            return super().dispatch(request, *args, **kwargs)

        raise Http404()
