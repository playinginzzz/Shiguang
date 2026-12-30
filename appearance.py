def theme(dark):
    bg,side,fg,dim,face,line,sel,dock=(
        ('#16161a','#1f1f24','#f6f6fa','#ababba','#2b2b32','#393942','#393554','#25252c') if dark else
        ('#ffffff','#f7f7fb','#232333','#717180','#ffffff','#e6e6ed','#ebe8ff','#ffffff'))
    return f"""
    QWidget {{font:10pt "Microsoft YaHei UI";color:{fg};background:{bg};selection-background-color:#7060df;}}
    #side,#side QWidget,#inspect,#inspect QWidget,QDialog {{background:{side};}}
    QLabel,#side QLabel,#inspect QLabel {{background:transparent;}}
    #title {{font-size:23px;font-weight:700;}}
    #pageTitle {{font-size:25px;font-weight:700;}}
    #subCount {{color:{dim};font-size:15px;}}
    #taskHeading {{font-size:18px;font-weight:650;}}
    #accentText {{color:{'#c6bcff' if dark else '#6453cb'};font-weight:600;}}
    QFrame#taskSummary {{background:{sel};border-radius:16px;}}
    #taskSummary QLabel {{background:transparent;}}
    QListWidget#batches {{background:{side};border-right:1px solid {line};padding-right:8px;}}
    QListWidget#batches::item {{height:54px;padding:5px 10px;border-radius:10px;}}
    QListWidget#batches::item:hover {{background:{bg};}}
    QListWidget#batches::item:selected {{background:{sel};color:{'#c6bcff' if dark else '#5744c1'};}}
    QProgressBar {{background:{line};border:none;border-radius:4px;max-height:8px;}}
    QProgressBar::chunk {{background:#7060df;border-radius:4px;}}
    QFrame#card {{background:{face};border:1px solid {line};border-radius:18px;}}
    #card QLabel {{background:transparent;}}
    QTabWidget::pane {{border:0;margin-top:12px;}}
    QTabBar::tab {{background:{face};color:{fg};border-radius:11px;padding:10px 23px;margin-right:5px;}}
    QTabBar::tab:selected {{background:#7060df;color:white;}}
    #side QListWidget::item {{height:35px;padding-left:10px;border-radius:10px;}}
    #side QListWidget::item:selected {{color:{'#c5baff' if dark else '#6352e3'};background:{sel};font-weight:600;}}
    #side QListWidget {{font-size:15px;}}
    #side QTreeWidget {{font-size:14px;}}
    QSlider::sub-page:horizontal {{background:#7060df;border-radius:2px;}}
    #brand {{font-size:23px;font-weight:bold;color:#7060df;}}
    #search {{background:{side};border-radius:10px;padding:8px 12px;border-top:1px solid {line};}}
    #side #primary {{padding:12px;font-size:16px;margin-bottom:5px;}}
    #side #brand {{color:{fg};}}
    #side #sidelink {{background:transparent;text-align:left;border:0;padding:6px 12px;}}
    #side #sidelink:hover {{background:{sel};}}
    QDialog QLabel,QDialog QCheckBox {{background:transparent;}}
    QMenu,QTableWidget,QComboBox QAbstractItemView {{background:{face};border:1px solid {line};padding:5px;outline:0;selection-background-color:{sel};selection-color:{fg};}}
    QMenu::item {{padding:7px 22px;border-radius:6px;}}
    QMenu::item:selected,QTableWidget::item:selected {{background:{sel};color:{fg};}}
    QHeaderView::section {{background:{side};color:{dim};padding:8px;border:0;border-bottom:1px solid {line};}}
    QComboBox::drop-down {{border:none;width:23px;}}
    QComboBox::down-arrow {{image:none;}}
    QRadioButton {{background:transparent;spacing:9px;padding:3px;}}
    QRadioButton::indicator {{width:15px;height:15px;border-radius:8px;background:{face};border:1px solid #aaa9ba;}}
    QRadioButton::indicator:checked {{background:qradialgradient(cx:0.5,cy:0.5,radius:0.52,fx:0.5,fy:0.5,stop:0 white,stop:0.43 white,stop:0.51 #7560e6,stop:1 #7560e6);border:1px solid #7560e6;}}
    QListWidget::indicator {{width:15px;height:15px;border-radius:5px;background:{face};border:1px solid #aaa9ba;}}
    QListWidget::indicator:checked {{border:1px solid #7560e6;background:#7560e6;}}
    QPushButton:disabled,#primary:disabled {{background:{side};color:{dim};border:1px solid {line};}}
    QToolTip {{background:{face};color:{fg};border:1px solid {line};padding:6px;}}
    #commands {{border:1px solid {line};}}
    #commands QLineEdit {{padding:12px;font-size:16px;}}
    #muted {{color:{dim};font-size:12px;}}
    QListWidget,QTreeWidget {{border:0;outline:none;}}
    QTreeWidget::item {{height:30px;padding-left:6px;border-radius:6px;}}
    QListWidget::item:selected,QTreeWidget::item:selected {{background:{sel};color:{fg};}}
    QListWidget::item:hover,QTreeWidget::item:hover {{background:{face};}}
    QPushButton,QLineEdit,QComboBox,#side QPushButton,#inspect QPushButton,#inspect QLineEdit {{
       background:{face};border:1px solid {line};border-radius:9px;padding:7px 11px;}}
    QPushButton:hover,#side QPushButton:hover,#inspect QPushButton:hover {{border:1px solid {dim};}}
    #side QPushButton:pressed,QLineEdit:focus {{border:1px solid #7060df;}}
    #primary,#side #primary,#inspect #primary {{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #7765ed,stop:1 #6250d6);color:white;font-weight:600;border:1px solid #7060df;border-top:1px solid #9585fc;}}
    #primary:hover,#side #primary:hover {{background:#7060df;}}
    #dock,#toast {{background:{dock};border:1px solid {line};border-radius:23px;}}
    #dock QPushButton,#dock QComboBox,#dock QSlider,#toast QPushButton {{background:transparent;border-radius:12px;padding:5px 7px;}}
    #dock QPushButton:hover,#toast QPushButton:hover {{background:{sel};}}
    QSlider::groove:horizontal {{height:4px;background:{line};}}
    QSlider::handle:horizontal {{background:{fg};width:12px;margin:-5px 0;border-radius:6px;}}
    QScrollBar:vertical {{background:transparent;width:7px;}}
    QScrollBar::handle:vertical {{background:rgba(128,126,149,65);min-height:24px;border-radius:4px;}}
    QScrollBar:horizontal {{background:{bg};height:9px;}}
    QScrollBar::handle:horizontal {{background:{line};min-width:24px;border-radius:4px;}}
    QScrollBar::add-line:horizontal,QScrollBar::sub-line:horizontal {{width:0;}}
    QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{height:0;}}
    #heroTitle {{font-size:32px;font-weight:700;}}
    #metric {{font-size:30px;font-weight:700;}}
    #eyebrow {{color:#8979ee;font-size:12px;font-weight:700;letter-spacing:2px;}}
    #side #section {{color:{dim};font-size:13px;font-weight:600;padding:5px 8px;}}
    #side {{border-right:1px solid {line};}}
    #header,#viewerHeader {{background:{bg};}}
    #accent,#inspect #accent {{color:{'#c5baff' if dark else '#5945c5'};background:{sel};border:1px solid {line};font-weight:600;}}
    #strong {{font-size:14px;font-weight:600;}}
    #bodyText,#description {{font-size:14px;}}
    #inspect #description {{background:{face};border:1px solid {line};border-radius:12px;padding:12px;}}
    #inspect {{border-left:1px solid {line};}}
    #inspect QScrollArea {{border:none;}}
    QPlainTextEdit {{background:{face};padding:7px;border:1px solid {line};border-radius:10px;}}
    QPlainTextEdit:focus,QLineEdit:focus,#inspect QLineEdit:focus {{border:1px solid #7665e6;}}
    #search {{background:{side};border:1px solid transparent;border-radius:10px;padding:6px 9px;}}
    #search:focus {{background:{face};border:1px solid #7865ee;}}
    #side #tool,#inspect #tool,#tool,#segment,#link,#dangerLink,#inspect #link,#inspect #dangerLink {{
        background:transparent;border:1px solid transparent;padding:3px;border-radius:8px;}}
    #tool:hover,#side #tool:hover,#inspect #tool:hover,#link:hover,#inspect #link:hover,#dangerLink:hover,#inspect #dangerLink:hover {{background:{sel};}}
    #link,#inspect #link {{color:{'#bcb0ff' if dark else '#5842c3'};}}
    #dangerLink,#inspect #dangerLink {{color:{'#ff8a88' if dark else '#bb3644'};}}
    #link:disabled,#inspect #link:disabled,#inspect #dangerLink:disabled {{color:{dim};}}
    #segments {{background:{'#2e2e36' if dark else '#ededf2'};border-radius:10px;}}
    #segment:checked {{background:{'#494653' if dark else '#ffffff'};border:1px solid {line};}}
    #tool:checked,#segment:hover,#tool:pressed {{background:{sel};}}
    #tool:focus,#side #tool:focus,#inspect #tool:focus,#segment:focus,QPushButton:focus {{border:1px solid #8876e9;}}
    QPushButton::menu-indicator {{image:none;width:0px;height:0px;}}
    #strip {{background:{side};border:0;}}
    #strip::item {{padding:2px;border:2px solid transparent;border-radius:9px;}}
    #strip::item:selected {{border:2px solid #7762e6;background:{sel};}}
    #reviewGroups,#reviewFooter {{background:{face};border:1px solid {line};border-radius:13px;}}
    #reviewGroups {{padding:5px;}}
    #reviewGroups::item {{padding:10px;border-radius:8px;}}
    #reviewGroups::item:selected {{background:{sel};color:{'#c7bcff' if dark else '#5942bb'};}}
    #reviewPhotos {{background:transparent;}}
    #private {{color:#329579;background:{'#203b36' if dark else '#edf9f5'};padding:6px 12px;border-radius:13px;}}
    """
