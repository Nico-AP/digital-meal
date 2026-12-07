import wagtail.fields
from django.db import migrations
from wagtail.blocks.migrations.migrate_operation import MigrateStreamData
from wagtail.blocks.migrations.operations import BaseBlockOperation

# Maps the previously stored hex values of ColorChoiceBlock to the new
# name-based values.
HEX_TO_NAME = {
    "#BFE2E0": "blue",
    "#C8C1E1": "purple",
    "#F7B17B": "orange",
    "#F5E165": "yellow",
    "#D6E297": "lightgreen",
    "#9BCEA4": "green",
    "#FFFFFF": "white",
    "#212529": "black",
}
NAME_TO_HEX = {name: hex_code for hex_code, name in HEX_TO_NAME.items()}

COLOR_FIELDS = [
    "background_color",
    "text_color",
    "button_background_color",
    "button_text_color",
]


class ConvertCtaColorsOperation(BaseBlockOperation):
    """
    Replaces the colour values of a CallToActionBlock according to a mapping.
    Values not in the mapping are left unchanged.
    """

    def __init__(self, mapping):
        super().__init__()
        self.mapping = mapping

    def apply(self, block_value):
        converted = dict(block_value)
        for field in COLOR_FIELDS:
            value = converted.get(field)
            if isinstance(value, str):
                # Hex codes are matched case-insensitively.
                key = value.upper() if value.startswith("#") else value
                converted[field] = self.mapping.get(key, value)
        return converted

    @property
    def operation_name_fragment(self):
        return "convert_cta_colors"


def convert_cta_colors(mapping):
    """
    Returns a RunPython function that applies the mapping to all CTA blocks in
    DigitalMealContentPage.body, including all page revisions.

    Wagtail's MigrateStreamData does the work, but is only used as a helper
    here because its own reverse operation is a no-op.
    """

    def run(apps, schema_editor):
        MigrateStreamData(
            app_name="website",
            model_name="DigitalMealContentPage",
            field_name="body",
            operations_and_block_paths=[
                (ConvertCtaColorsOperation(mapping), "call_to_action"),
            ],
        ).migrate_stream_data_forward(apps, schema_editor)

    return run


class Migration(migrations.Migration):
    dependencies = [
        ("website", "0005_alter_digitalmealcontentpage_body"),
    ]

    operations = [
        # Switch ColorChoiceBlock values from hex codes to colour names.
        migrations.AlterField(
            model_name='digitalmealcontentpage',
            name='body',
            field=wagtail.fields.StreamField([('intro_text', 1), ('heading', 2), ('paragraph', 3), ('list', 5), ('image', 6), ('video', 7), ('call_to_action', 14)], block_lookup={0: ('wagtail.blocks.RichTextBlock', (), {'features': ['bold', 'italic', 'link']}), 1: ('wagtail.blocks.StructBlock', [[('text', 0)]], {}), 2: ('wagtail.blocks.CharBlock', (), {'form_classname': 'full title', 'icon': 'title'}), 3: ('wagtail.blocks.RichTextBlock', (), {'icon': 'pilcrow'}), 4: ('wagtail.blocks.CharBlock', (), {'label': 'List'}), 5: ('wagtail.blocks.ListBlock', (4,), {'icon': 'list-ul'}), 6: ('wagtail.images.blocks.ImageChooserBlock', (), {}), 7: ('wagtailvideos.blocks.VideoChooserBlock', (), {}), 8: ('wagtail.blocks.TextBlock', (), {'required': False}), 9: ('wagtail.blocks.RichTextBlock', (), {'features': ['bold', 'italic', 'document-link', 'link', 'ol', 'ul'], 'required': False}), 10: ('wagtail.blocks.TextBlock', (), {'label': 'Link text'}), 11: ('wagtail.blocks.URLBlock', (), {'label': 'Link URL'}), 12: ('wagtail.blocks.ChoiceBlock', [], {'choices': [('_self', 'Same tab'), ('_blank', 'New tab')], 'label': 'Link target'}), 13: ('wagtail.blocks.ChoiceBlock', [], {'choices': [('blue', 'Blue'), ('purple', 'Purple'), ('orange', 'Orange'), ('yellow', 'Yellow'), ('lightgreen', 'Lightgreen'), ('green', 'Green'), ('white', 'White'), ('black', 'Black')]}), 14: ('wagtail.blocks.StructBlock', [[('title', 8), ('text', 9), ('cta_linktext', 10), ('cta_link', 11), ('cta_link_target', 12), ('background_color', 13), ('text_color', 13), ('button_background_color', 13), ('button_text_color', 13)]], {})}),
        ),
        # Convert stored values in pages and all revisions, so that drafts and
        # reverts keep their colours. Reversing converts names back to hex.
        migrations.RunPython(
            convert_cta_colors(HEX_TO_NAME),
            reverse_code=convert_cta_colors(NAME_TO_HEX),
        ),
    ]
