from collections.abc import Iterable

from ddm.questionnaire.models import QuestionBase, QuestionItem


def get_response_serializer_context(project_ids: Iterable[int]) -> dict:
    """
    Build the context that ddm's (>3.0.0b4) ResponseSerializer needs to resolve
    variable names in the response data.

    Args:
        project_ids: Primary keys of the projects the responses belong to.

    Returns:
        A dict with "question_variable_names" and "item_variable_names" associated
        with the given project_ids.
    """
    project_ids = list(project_ids)
    question_names = dict(
        QuestionBase.objects.filter(project_id__in=project_ids).values_list(
            "id", "variable_name"
        )
    )
    item_names = {
        row["id"]: f"{row['question__variable_name']}-{row['value']}"
        for row in QuestionItem.objects.filter(
            question__project_id__in=project_ids
        ).values("id", "value", "question__variable_name")
    }
    return {
        "question_variable_names": question_names,
        "item_variable_names": item_names,
    }
