from django.urls import path

from digitalmeal.my_dm.questionnaire import views

app_name = "questionnaire"
urlpatterns = [
    path(
        "questionnaire/",
        views.MDMQuestionnaireView.as_view(),
        name="questionnaire",
    ),
]
