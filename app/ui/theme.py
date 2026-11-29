"""Styles de base adaptés au tactile, avec palette fournie par le thème actif."""
import re

from .scale import scale_stylesheet

STYLESHEET = """
QWidget {
    background-color: #14122b;
    color: #f4f1ff;
    font-family: "Segoe UI", sans-serif;
    font-size: 22px;
}
QLabel#title   { font-size: 56px; font-weight: 700; color: #ffd166; }
QLabel#heading { font-size: 40px; font-weight: 700; color: #ffd166; }
QLabel#note    { font-size: 24px; color: #b8b2d9; }
QLabel#guestSelectPrompt {
    background: #201d40;
    border: 1px solid rgba(255, 255, 255, 0.16);
    border-radius: 14px;
    color: #ffd166;
    font-size: 24px;
    font-weight: 700;
}
QLabel#summary { font-size: 18px; color: #8f89b5; }
QLabel#adminHeading { font-size: 30px; font-weight: 700; color: #ffd166; }
QLabel#adminStatus {
    background: #201d40;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 10px;
    padding: 8px 12px;
    font-size: 16px;
}
QDialog#adminDialog QLabel { font-size: 16px; }
QDialog#adminDialog QLabel#adminHeading { font-size: 30px; }
QDialog#adminDialog QLabel#adminStatus { font-size: 16px; }
QDialog#adminDialog QGroupBox {
    border: 1px solid rgba(255, 255, 255, 0.16);
    border-radius: 12px;
    margin-top: 12px;
    padding-top: 8px;
    font-size: 18px;
    font-weight: 600;
    color: #ffd166;
}
QDialog#adminDialog QGroupBox::title {
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 6px;
}
QDialog#adminDialog QTabWidget::pane {
    border: 1px solid rgba(255, 255, 255, 0.16);
    border-radius: 12px;
    background: #17152f;
}
QDialog#adminDialog QTabBar::tab {
    background: #201d40;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-top-left-radius: 10px;
    border-top-right-radius: 10px;
    padding: 8px 18px;
    min-height: 34px;
    font-size: 17px;
}
QDialog#adminDialog QTabBar::tab:selected {
    background: #3b3680;
    color: #ffd166;
}
QDialog#adminDialog QPushButton {
    border-radius: 12px;
    padding: 7px 12px;
    font-size: 17px;
}
QDialog#adminDialog QPushButton#adminPatternSetting { font-size: 17px; }
QDialog#adminDialog QComboBox, QDialog#adminDialog QCheckBox { font-size: 16px; }

QPushButton {
    border: 2px solid rgba(255, 255, 255, 0.2);
    border-top-color: rgba(255, 255, 255, 0.42);
    border-bottom-color: rgba(0, 0, 0, 0.34);
    border-radius: 22px;
    padding: 18px 36px;
    font-size: 30px;
    font-weight: 600;
}
QPushButton#adminAuthButton { border-radius: 14px; padding: 6px 12px; font-size: 19px; }
QPushButton#adminAuthKey { border-radius: 14px; padding: 2px; font-size: 28px; }
QPushButton#adminPatternSetting { border-radius: 14px; padding: 6px 12px; font-size: 18px; }
QPushButton:hover { border-color: rgba(255, 255, 255, 0.58); }
QPushButton:pressed {
    border-top-color: rgba(0, 0, 0, 0.28);
    border-bottom-color: rgba(255, 255, 255, 0.24);
}
QPushButton#formatOptionButton { border-radius: 16px; padding: 10px 18px; font-size: 23px; }
QPushButton#orientationOptionButton { border-radius: 14px; padding: 5px 10px; font-size: 20px; }
QPushButton#guestNameButton { border-radius: 14px; padding: 6px 10px; font-size: 22px; }
QPushButton:disabled { color: rgba(244, 241, 255, 0.48); background: #2b2757; border-color: transparent; }
QPushButton#guestWheelSpinButton {
    background: #2b2757;
    color: #ffd166;
    border: 1px solid rgba(255, 209, 102, 0.48);
    border-radius: 18px;
    padding: 8px 24px;
    font-size: 19px;
    font-weight: 600;
}
QPushButton#guestWheelSpinButton:hover { background: #3b3680; border-color: #ffd166; }
QPushButton#guestWheelSpinButton:disabled { color: #8f89b5; border-color: rgba(255, 255, 255, 0.08); }
QLabel#challengeGateHint {
    background: #30243c;
    border: 1px solid rgba(255, 209, 102, 0.6);
    border-radius: 12px;
    color: #ffd166;
    padding: 10px 14px;
    font-size: 18px;
    font-weight: 600;
}
QPushButton[variant="primary"] {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #ff78a8, stop:0.42 #f4518c, stop:1 #c92f68);
    color: #ffffff; border-color: rgba(255, 255, 255, 0.24);
}
QPushButton[variant="primary"]:pressed { background: #d93a75; }
QPushButton[variant="secondary"] {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #514b9b, stop:0.42 #393474, stop:1 #211e49);
    color: #f4f1ff;
}
QPushButton[variant="secondary"]:pressed { background: #3b3680; }
QPushButton[variant="man"] {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #69afff, stop:0.42 #3988e8, stop:1 #1d579f);
    color: #ffffff; border-color: rgba(255, 255, 255, 0.24);
}
QPushButton[variant="man"]:pressed { background: #2465b8; }
QPushButton[variant="woman"] {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #ff91bf, stop:0.42 #e85b98, stop:1 #b93670);
    color: #ffffff; border-color: rgba(255, 255, 255, 0.24);
}
QPushButton[variant="woman"]:pressed { background: #cf477f; }
QPushButton[variant="notListed"] {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #62d18f, stop:0.42 #32a866, stop:1 #1d7043);
    color: #ffffff; border-color: rgba(255, 255, 255, 0.24);
}
QPushButton[variant="notListed"]:pressed { background: #247a4b; }
QPushButton[variant="surprise"] {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #ad8aff, stop:0.42 #8154eb, stop:1 #542db1);
    color: #ffffff; border-color: rgba(255, 255, 255, 0.24);
}
QPushButton[variant="surprise"]:pressed { background: #6336c9; }
QPushButton[variant="danger"] {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #e15a50, stop:0.42 #b3261e, stop:1 #791812);
    color: #ffffff; border-color: rgba(255, 255, 255, 0.2);
}
QPushButton[variant="danger"]:pressed { background: #8c1d18; }
QPushButton[variant="guestbook"] {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #ffe38d, stop:0.45 @guestbook_color@, stop:1 #e8a83d);
    color: #0b0a1a;
    border-color: rgba(255, 209, 102, 0.7);
}
QPushButton[variant="guestbook"]:pressed { background: @guestbook_pressed_color@; }

QPushButton[variant="key"]         { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #3b3680, stop:1 #2b2757); color: #f4f1ff; border-radius: 14px; padding: 6px 4px; font-size: 30px; font-weight: 600; }
QPushButton[variant="key"]:pressed { background: #ff4d8d; }
QPushButton#compactKeyButton { border-radius: 10px; padding: 2px 2px; font-size: 25px; }
QPushButton#emailNavButton { border-radius: 16px; padding: 7px 18px; font-size: 24px; }
QLabel#mailfield { font-size: 44px; font-weight: 600; color: #ffd166; background-color: #0b0a1a; border-radius: 16px; padding: 14px 24px; }
QLabel#search    { font-size: 34px; color: #ffd166; }
QLabel#error     { font-size: 26px; color: #ff6b6b; }
QLabel#badge     { font-size: 18px; font-weight: 600; padding: 6px 16px; border-radius: 14px; color: #14122b; background-color: #ffb347; }
QLabel#badge[level="error"] { color: #ffffff; background-color: #e5484d; }
QLabel#challengeReference { background-color: #201d40; border: 2px solid rgba(255, 255, 255, 0.16); border-radius: 24px; color: #b8b2d9; font-size: 24px; padding: 12px; }

QToolButton { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #3b3680, stop:1 #2b2757); border: 1px solid rgba(255, 255, 255, 0.16); border-radius: 16px; padding: 10px; font-size: 18px; }
QToolButton:hover { border-color: rgba(255, 255, 255, 0.42); }
QToolButton:pressed { background: #3b3680; }
QToolButton#virtualMaskButton { border-radius: 10px; padding: 2px; }
QToolButton#virtualMaskButton:checked { border: 3px solid #ffd166; background: #3b3680; }
QToolButton#captureChoiceButton { border-radius: 10px; padding: 2px; }
QToolButton#captureChoiceButton:checked { border: 3px solid #ffd166; background: #3b3680; }
QToolButton#photoStickerButton { border-radius: 12px; padding: 2px; }
QToolButton#photoStickerControl { min-width: 54px; min-height: 46px; padding: 2px; font-size: 27px; font-weight: 700; }
QPushButton#styleCard {
    background: #201d40;
    border: 2px solid rgba(255, 255, 255, 0.18);
    border-radius: 16px;
    padding: 6px;
    font-size: 20px;
}
QPushButton#styleCard:hover { border-color: rgba(255, 255, 255, 0.55); background: #29264f; }
QPushButton#styleCard:checked { border: 3px solid #ffd166; background: #302b5d; }
QLabel#styleThumbnail { background-color: #0b0a1a; border-radius: 8px; color: #b8b2d9; font-size: 14px; }
QLabel#styleCardLabel { background: transparent; color: #f4f1ff; font-size: 17px; font-weight: 600; }
QLabel#styleGalleryTitle { background: transparent; color: #ffd166; font-size: 18px; font-weight: 700; }
QWidget#reviewScreen QCheckBox { spacing: 12px; font-size: 20px; }
QWidget#reviewScreen QCheckBox::indicator { width: 28px; height: 28px; }
QWidget#reviewScreen QCheckBox::indicator:unchecked { border: 2px solid #b8b2d9; border-radius: 6px; background: #201d40; }
QWidget#reviewScreen QCheckBox::indicator:checked { border: 2px solid #ffd166; border-radius: 6px; background: #3b3680; }
QFrame#boothFrame, QStackedWidget { background-color: transparent; }
QScrollArea, QScrollArea > QWidget > QWidget { background-color: transparent; }
"""


def build_stylesheet(scale: float | None = None, theme=None) -> str:
    """STYLESHEET dont les tailles sont à l'échelle de l'écran et les couleurs viennent du thème."""
    stylesheet = STYLESHEET
    if theme is not None:
        colors = theme.colors
        replacements = {
            "#14122b": colors["background"], "#f4f1ff": colors["text"], "#ffd166": colors["accent"],
            "#b8b2d9": colors["muted"], "#8f89b5": colors["summary"], "#ff4d8d": colors["primary"],
            "#d93a75": colors["primary_pressed"], "#2b2757": colors["secondary"],
            "#3b3680": colors["secondary_pressed"], "#0b0a1a": colors["mail_background"],
            "#ff6b6b": colors["error"], "#ffb347": colors["warning"], "#b3261e": colors["danger"],
            "#8c1d18": colors["danger_pressed"], "#e5484d": colors["badge_error"],
            "#3988e8": colors["man"], "#2465b8": colors["man_pressed"],
            "#f36da8": colors["woman"], "#cf477f": colors["woman_pressed"],
            "#39a96b": colors["green"], "#247a4b": colors["green_pressed"],
            "#8b5cf6": colors["surprise"], "#6336c9": colors["surprise_pressed"],
            "#201d40": colors["panel"], "#29264f": colors["panel_hover"],
            "#302b5d": colors["panel_selected"],
            "#ffc44d": colors["reference_border"], "#ffcd5f": colors["challenge_title"],
            "#12102a": colors["challenge_panel"], "#ffffff": colors["white"],
        }
        pattern = re.compile("|".join(re.escape(color) for color in replacements))
        stylesheet = pattern.sub(lambda match: replacements[match.group(0)], stylesheet)
    palette = theme.colors if theme is not None else {
        "guestbook": "#ffd166", "guestbook_pressed": "#ffb347",
    }
    stylesheet = stylesheet.replace("@guestbook_color@", palette["guestbook"])
    stylesheet = stylesheet.replace("@guestbook_pressed_color@", palette["guestbook_pressed"])
    return scale_stylesheet(stylesheet, scale)
