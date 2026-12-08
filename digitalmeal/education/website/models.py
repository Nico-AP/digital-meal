from wagtail import blocks
from wagtail.admin.panels import FieldPanel
from wagtail.fields import StreamField
from wagtail.images.blocks import ImageChooserBlock
from wagtail.models import Page
from wagtailvideos.blocks import VideoChooserBlock


class IntroTextBlock(blocks.StructBlock):
    text = blocks.RichTextBlock(features=["bold", "italic", "link"])

    class Meta:
        icon = "edit"
        label = "Intro Text"


class ColorChoiceBlock(blocks.ChoiceBlock):
    """
    Color choices according to the main colors defined in
    Digital Meal's corporate design plus black and white.

    The values are used as CSS class suffixes (cta-bg-<value>, cta-fg-<value>),
    defined in website/css/call_to_action.css.
    """

    choices = [
        ("blue", "Blue"),
        ("purple", "Purple"),
        ("orange", "Orange"),
        ("yellow", "Yellow"),
        ("lightgreen", "Lightgreen"),
        ("green", "Green"),
        ("white", "White"),
        ("black", "Black"),
    ]

    class Meta:
        icon = "pick"


class LinkTargetChoiceBlock(blocks.ChoiceBlock):
    """
    Choices for how a link should open the new page.
    """

    choices = [("_self", "Same tab"), ("_blank", "New tab")]

    class Meta:
        icon = "pick"


class CallToActionBlock(blocks.StructBlock):
    """
    A page-spanning block that can be used to highlight certain information.
    """

    title = blocks.TextBlock(required=False)
    text = blocks.RichTextBlock(
        features=["bold", "italic", "document-link", "link", "ol", "ul"], required=False
    )
    cta_linktext = blocks.TextBlock(label="Link text")
    cta_link = blocks.URLBlock(label="Link URL")
    cta_link_target = LinkTargetChoiceBlock(label="Link target", default="_blank")
    background_color = ColorChoiceBlock(default="yellow")
    text_color = ColorChoiceBlock(default="black")
    button_background_color = ColorChoiceBlock(default="orange")
    button_text_color = ColorChoiceBlock(default="black")

    def get_form_context(self, value, prefix="", errors=None):
        context = super().get_form_context(value, prefix=prefix, errors=errors)
        context["advanced_fields"] = [
            "background color",
            "text color",
            "button background color",
            "button text color",
        ]
        return context

    class Meta:
        icon = "edit"
        label = "Call to Action"
        template = "website/components/call_to_action.html"
        form_template = "website/wagtail_forms/call_to_action.html"


class DigitalMealContentPage(Page):
    """
    Default page model used for pages created in the wagtail CMS.
    """

    template = "website/wagtail_content.html"

    body = StreamField(
        [
            ("intro_text", IntroTextBlock()),
            ("heading", blocks.CharBlock(form_classname="full title", icon="title")),
            ("paragraph", blocks.RichTextBlock(icon="pilcrow")),
            ("list", blocks.ListBlock(blocks.CharBlock(label="List"), icon="list-ul")),
            ("image", ImageChooserBlock()),
            ("video", VideoChooserBlock()),
            ("call_to_action", CallToActionBlock()),
        ],
        use_json_field=True,
    )

    content_panels = Page.content_panels + [
        FieldPanel("body", classname="full"),
    ]
