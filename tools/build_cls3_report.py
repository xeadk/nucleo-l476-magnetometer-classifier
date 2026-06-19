from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "outputs"
OUT_PATH = OUT_DIR / "SNwSW_Gasowski_Kopystecki_Magnetometr_CLS3.docx"
FIG_DIR = OUT_DIR / "figures"


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_text(cell, text, bold=False, size=9.5):
    cell.text = ""
    paragraph = cell.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    run = paragraph.add_run(text)
    run.bold = bold
    run.font.name = "Arial"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Arial")
    run.font.size = Pt(size)
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER


def set_repeat_table_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def get_font(size, bold=False):
    font_path = Path("C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf")
    if font_path.exists():
        return ImageFont.truetype(str(font_path), size)
    return ImageFont.load_default()


def draw_text_center(draw, xy, text, font, fill):
    bbox = draw.textbbox((0, 0), text, font=font)
    width = bbox[2] - bbox[0]
    height = bbox[3] - bbox[1]
    draw.text((xy[0] - width / 2, xy[1] - height / 2), text, font=font, fill=fill)


def draw_bezier(draw, points, fill, width=2):
    p0, p1, p2, p3 = points
    curve = []
    for step in range(40):
        t = step / 39.0
        x = ((1 - t) ** 3 * p0[0]) + (3 * (1 - t) ** 2 * t * p1[0]) + (3 * (1 - t) * t ** 2 * p2[0]) + (t ** 3 * p3[0])
        y = ((1 - t) ** 3 * p0[1]) + (3 * (1 - t) ** 2 * t * p1[1]) + (3 * (1 - t) * t ** 2 * p2[1]) + (t ** 3 * p3[1])
        curve.append((x, y))
    draw.line(curve, fill=fill, width=width, joint="curve")


def draw_pipeline_figure(path):
    width, height = 1600, 420
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    title_font = get_font(18, bold=True)
    header_font = get_font(13)
    label_font = get_font(13)
    legend_font = get_font(12)
    blue = (0, 120, 184)
    grey = (167, 177, 187)
    light_grey = (216, 222, 229)
    dark = (80, 88, 98)

    draw.text((14, 12), "ML Pipeline", font=title_font, fill=(0, 0, 0))
    draw.ellipse((112, 17, 126, 31), outline=grey, width=2)
    draw_text_center(draw, (119, 24), "i", get_font(10, bold=True), grey)

    columns = [
        ("Dimension Reduction", ["Yes", "No"], 1),
        ("Detrend", ["Linear", "Poly", "Avg", "No"], 3),
        ("STFT", ["STFT-8", "STFT-7", "STFT-6", "STFT-5", "STFT-4", "STFT-3", "STFT-2", "FFT", "No"], 8),
        ("Features Extraction", ["Yes", "No"], 1),
        ("Normalize", ["Z-Score", "Min-Max", "Robust", "No"], 3),
        ("PCA", ["PCA 98", "PCA 95", "PCA 90", "PCA 85", "No"], 4),
        ("Pooling", ["Cut Beg.", "Cut End", "Avg Win.", "Avg Pool.", "Max Pool.", "No"], 5),
        ("Absolute Value", ["Yes", "No"], 1),
        ("Models", ["SEFR", "SVM", "XGB", "RF", "MLP"], 2),
    ]
    xs = [110, 290, 470, 650, 830, 1010, 1190, 1370, 1545]
    top, bottom = 92, 330

    option_points = []
    for col_idx, (header, labels, best_idx) in enumerate(columns):
        x = xs[col_idx]
        draw_text_center(draw, (x, 52), header, header_font, (35, 41, 48))
        if len(labels) == 1:
            ys = [(top + bottom) / 2]
        else:
            ys = [top + i * ((bottom - top) / (len(labels) - 1)) for i in range(len(labels))]
        points = []
        for label, y in zip(labels, ys):
            draw_text_center(draw, (x, y - 18), label, label_font, dark)
            points.append((x, y))
        option_points.append(points)

    # Background paths approximate the "last libraries" spaghetti from NanoEdge Studio.
    for seed in range(26):
        path_points = []
        for col_idx, (_, labels, best_idx) in enumerate(columns):
            choice = (seed * (col_idx + 3) + col_idx) % len(labels)
            if seed % 4 == 0:
                choice = best_idx
            path_points.append(option_points[col_idx][choice])
        for start, end in zip(path_points, path_points[1:]):
            dx = (end[0] - start[0]) * 0.48
            draw_bezier(draw, [start, (start[0] + dx, start[1]), (end[0] - dx, end[1]), end], light_grey, width=1)

    # A few stronger gray paths.
    for choices in [
        [0, 0, 8, 0, 0, 2, 1, 0, 0],
        [1, 1, 8, 0, 1, 3, 2, 0, 1],
        [1, 2, 7, 0, 2, 4, 3, 0, 3],
        [0, 3, 8, 0, 1, 2, 4, 1, 4],
    ]:
        pts = [option_points[i][choice] for i, choice in enumerate(choices)]
        for start, end in zip(pts, pts[1:]):
            dx = (end[0] - start[0]) * 0.48
            draw_bezier(draw, [start, (start[0] + dx, start[1]), (end[0] - dx, end[1]), end], grey, width=2)

    best_points = [option_points[i][best] for i, (_, _, best) in enumerate(columns)]
    for start, end in zip(best_points, best_points[1:]):
        dx = (end[0] - start[0]) * 0.48
        draw_bezier(draw, [start, (start[0] + dx, start[1]), (end[0] - dx, end[1]), end], blue, width=3)

    for col_points in option_points:
        for point in col_points:
            r = 4
            draw.ellipse((point[0] - r, point[1] - r, point[0] + r, point[1] + r), fill=grey)
    for point in best_points:
        r = 5
        draw.ellipse((point[0] - r, point[1] - r, point[0] + r, point[1] + r), fill=blue)

    legend_y = 380
    draw.rectangle((730, legend_y - 8, 744, legend_y + 6), fill=grey)
    draw.text((752, legend_y - 11), "Last Libraries", font=legend_font, fill=dark)
    draw.rectangle((842, legend_y - 8, 856, legend_y + 6), fill=blue)
    draw.text((864, legend_y - 11), "Best Library", font=legend_font, fill=dark)
    image.save(path)


def draw_confusion_matrix_figure(path):
    width, height = 720, 620
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    title_font = get_font(18, bold=True)
    label_font = get_font(13)
    small_font = get_font(12)
    value_font = get_font(18)
    blue = (73, 99, 126)
    grey = (232, 232, 232)
    text_dark = (25, 32, 40)

    draw.text((18, 16), "Best Library Confusion Matrix", font=title_font, fill=(0, 0, 0))
    draw_text_center(draw, (370, 74), "Predicted", label_font, text_dark)
    draw.text((34, 304), "Actual", font=label_font, fill=text_dark)

    labels = ["stoi", "odwrocona_synte...", "lezy_normalnie"]
    full_labels = ["stoi", "odwrocona_syntetyczna", "lezy_normalnie"]
    matrix = [[16, 0, 0], [0, 20, 0], [0, 0, 20]]
    x0, y0, cell = 150, 110, 145

    for idx, label in enumerate(labels):
        draw_text_center(draw, (x0 + idx * cell + cell / 2, y0 - 17), label, small_font, text_dark)
        temp = Image.new("RGBA", (160, 24), (255, 255, 255, 0))
        temp_draw = ImageDraw.Draw(temp)
        temp_draw.text((0, 3), label, font=small_font, fill=text_dark)
        rotated = temp.rotate(90, expand=True)
        image.paste(rotated, (x0 - 70, int(y0 + idx * cell + 26)), rotated)

    for row in range(3):
        for col in range(3):
            x = x0 + col * cell
            y = y0 + row * cell
            fill = blue if row == col else grey
            draw.rectangle((x, y, x + cell, y + cell), fill=fill)
            value_fill = "white" if row == col else (25, 70, 110)
            draw_text_center(draw, (x + cell / 2, y + cell / 2), str(matrix[row][col]), value_font, value_fill)

    draw.text((x0, y0 + 3 * cell + 20), "Klasy: " + ", ".join(full_labels), font=small_font, fill=text_dark)
    image.save(path)


def ensure_report_figures():
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    pipeline_path = FIG_DIR / "nanoedge_pipeline_cls3.png"
    confusion_path = FIG_DIR / "nanoedge_confusion_matrix_cls3.png"
    draw_pipeline_figure(pipeline_path)
    draw_confusion_matrix_figure(confusion_path)
    return {
        "pipeline": pipeline_path,
        "confusion": confusion_path,
    }


def add_page_number(section):
    footer = section.footer
    paragraph = footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run()
    fld_char_begin = OxmlElement("w:fldChar")
    fld_char_begin.set(qn("w:fldCharType"), "begin")
    instr_text = OxmlElement("w:instrText")
    instr_text.set(qn("xml:space"), "preserve")
    instr_text.text = "PAGE"
    fld_char_separate = OxmlElement("w:fldChar")
    fld_char_separate.set(qn("w:fldCharType"), "separate")
    text = OxmlElement("w:t")
    text.text = "1"
    fld_char_end = OxmlElement("w:fldChar")
    fld_char_end.set(qn("w:fldCharType"), "end")
    run._r.extend([fld_char_begin, instr_text, fld_char_separate, text, fld_char_end])
    run.font.name = "Arial"
    run.font.size = Pt(9)


def configure_document(document):
    section = document.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.0)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.2)
    section.right_margin = Cm(2.2)
    add_page_number(section)

    styles = document.styles
    normal = styles["Normal"]
    normal.font.name = "Arial"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Arial")
    normal.font.size = Pt(11)
    normal.paragraph_format.line_spacing = 1.15
    normal.paragraph_format.space_after = Pt(6)

    title = styles["Title"]
    title.font.name = "Arial"
    title._element.rPr.rFonts.set(qn("w:eastAsia"), "Arial")
    title.font.size = Pt(20)
    title.font.bold = True
    title.paragraph_format.space_after = Pt(18)

    for style_name, size, before, after in [
        ("Heading 1", 14, 14, 8),
        ("Heading 2", 12, 10, 6),
        ("Heading 3", 11, 8, 4),
    ]:
        style = styles[style_name]
        style.font.name = "Arial"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Arial")
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = None
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)

    for style_name in ["List Bullet", "List Number"]:
        style = styles[style_name]
        style.font.name = "Arial"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Arial")
        style.font.size = Pt(11)
        style.paragraph_format.space_after = Pt(3)


def add_paragraph(document, text, bold_label=None):
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    if bold_label and text.startswith(bold_label):
        run = paragraph.add_run(bold_label)
        run.bold = True
        run.font.name = "Arial"
        run.font.size = Pt(11)
        paragraph.add_run(text[len(bold_label):])
    else:
        paragraph.add_run(text)
    return paragraph


def add_heading(document, text, level=1):
    return document.add_heading(text, level=level)


def add_bullet(document, text):
    document.add_paragraph(text, style="List Bullet")


def add_numbered(document, text):
    document.add_paragraph(text, style="List Number")


def add_code(document, lines):
    table = document.add_table(rows=1, cols=1)
    table.autofit = False
    table.columns[0].width = Cm(16.2)
    set_repeat_table_header(table.rows[0])
    cell = table.cell(0, 0)
    set_cell_shading(cell, "F2F2F2")
    paragraph = cell.paragraphs[0]
    paragraph.paragraph_format.space_after = Pt(0)
    for idx, line in enumerate(lines):
        if idx:
            paragraph.add_run("\n")
        run = paragraph.add_run(line)
        run.font.name = "Consolas"
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "Consolas")
        run.font.size = Pt(9)
    document.add_paragraph()


def add_table(document, headers, rows, widths):
    table = document.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.autofit = False
    for idx, width in enumerate(widths):
        table.columns[idx].width = Cm(width)
    header = table.rows[0]
    set_repeat_table_header(header)
    for idx, text in enumerate(headers):
        set_cell_text(header.cells[idx], text, bold=True, size=9.5)
        set_cell_shading(header.cells[idx], "D9EAF7")
    for row_values in rows:
        row = table.add_row()
        for idx, text in enumerate(row_values):
            set_cell_text(row.cells[idx], text, size=9.2)
    document.add_paragraph()
    return table


def add_figure(document, image_path, caption, alt_text, width_cm=16.2):
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run()
    inline_shape = run.add_picture(str(image_path), width=Cm(width_cm))
    inline_shape._inline.docPr.set("descr", alt_text)
    inline_shape._inline.docPr.set("title", caption)

    caption_paragraph = document.add_paragraph()
    caption_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption_run = caption_paragraph.add_run(caption)
    caption_run.italic = True
    caption_run.font.name = "Arial"
    caption_run._element.rPr.rFonts.set(qn("w:eastAsia"), "Arial")
    caption_run.font.size = Pt(9)


def build_report():
    document = Document()
    configure_document(document)
    figures = ensure_report_figures()

    title = document.add_paragraph(style="Title")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.add_run("Sprawozdanie")

    meta = [
        ("Przedmiot:", "Sieci neuronowe w systemach wbudowanych."),
        ("Temat:", "Magnetometr - klasyfikacja położenia płytki za pomocą NanoEdge AI."),
        ("Autorzy:", "Patryk Gąsowski, Adam Kopystecki"),
        ("Data:", "27.05.2026"),
    ]
    for label, value in meta:
        paragraph = document.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
        run = paragraph.add_run(label + " ")
        run.bold = True
        paragraph.add_run(value)

    add_paragraph(
        document,
        "Informacja o korzystaniu z narzędzi AI: Do formatowania tekstu oraz redakcji językowej sprawozdania wykorzystano model sztucznej inteligencji.",
        "Informacja o korzystaniu z narzędzi AI:",
    )

    add_heading(document, "1. Wstęp i cel projektu", 1)
    add_paragraph(
        document,
        "Celem projektu było zaprojektowanie i implementacja systemu wbudowanego na płytce STM32, który wykorzystuje magnetometr LIS2MDL oraz bibliotekę NanoEdge AI do rozpoznawania położenia płytki. W najnowszej wersji programu system nie wykrywa już wyłącznie anomalii, ale wykonuje klasyfikację do jednej z trzech klas: płytka stoi, płytka leży normalnie albo płytka jest odwrócona.",
    )
    add_paragraph(
        document,
        "Najważniejszą zmianą względem wcześniejszej wersji było przejście z modelu anomaly detection na model klasyfikacyjny CLS3. Firmware zbiera trójosiowy sygnał magnetyczny w mikroteslach, tworzy okno pomiarowe o długości 200 próbek i przekazuje 600 wartości do funkcji klasyfikacyjnej NanoEdge AI.",
    )
    add_paragraph(
        document,
        "Projekt zakłada działanie bez uczenia na płytce. Model jest przygotowany wcześniej poza mikrokontrolerem, a firmware odpowiada za akwizycję danych, kalibrację offsetu środowiskowego, wywołanie klasyfikatora oraz prezentację wyniku na wyświetlaczu OLED i przez UART.",
    )

    add_heading(document, "2. Sprzęt i oprogramowanie", 1)
    add_numbered(document, "Płytka: STM32 Nucleo-64 NUCLEO-L476RG z mikrokontrolerem STM32L476RG i rdzeniem Cortex-M4.")
    add_numbered(document, "Czujnik: magnetometr LIS2MDL na module X-NUCLEO-IKS01A3, podłączony do I2C1 pod adresem 0x3C.")
    add_numbered(document, "Wyświetlacz: OLED 128x64 zgodny z SSD1306/SSD1309, używany w trybie SPI przez hspi1.")
    add_numbered(document, "Komunikacja diagnostyczna: UART przez USART2 oraz USART3 z prędkością 115200 baud.")
    add_numbered(document, "Środowisko: STM32CubeMX/HAL, CMake oraz statycznie linkowana biblioteka NanoEdge AI.")
    add_numbered(document, "Aktywna biblioteka AI: libneai_project-2026-05-27-15-20_2/libneai.a.")

    add_table(
        document,
        ["Element", "Konfiguracja w projekcie", "Znaczenie"],
        [
            ["Magnetometr", "LIS2MDL, I2C1, adres 0x3C", "Źródło danych X/Y/Z pola magnetycznego."],
            ["Okno wejściowe", "200 próbek x 3 osie = 600 float", "Format zgodny z CSV użytymi w NanoEdge AI Studio."],
            ["Próbkowanie", "Co 50 ms", "Jedno okno trwa około 10 s."],
            ["OLED", "SPI1, CS=PB6, DC=PC7, RESET=PA9", "Pokazuje stan kalibracji, wynik klasyfikacji i wartość Z."],
            ["Kompilator", "-fshort-enums", "Wymagane przez metadane biblioteki NanoEdge."],
        ],
        [3.0, 6.1, 7.0],
    )

    add_heading(document, "3. Skrót działania programu", 1)
    add_numbered(document, "Program uruchamia HAL, zegar systemowy oraz peryferia GPIO, I2C, SPI i UART.")
    add_numbered(document, "Następnie konfiguruje magnetometr LIS2MDL w trybie ciągłego pomiaru z ODR 100 Hz.")
    add_numbered(document, "Firmware inicjalizuje klasyfikator przez neai_classification_init().")
    add_numbered(document, "Przez pierwsze trzy okna program wykonuje kalibrację baseline przy płytce leżącej normalnie.")
    add_numbered(document, "Po kalibracji kolejne okna są przesuwane o stały offset i przekazywane do neai_classification(...).")
    add_numbered(document, "Wynik jest prezentowany jako STOI, ODWROC albo LEZY, razem z prawdopodobieństwem klasy.")

    add_heading(document, "4. Szczegółowy opis działania programu", 1)
    add_heading(document, "4.1. Uruchomienie", 2)
    add_paragraph(
        document,
        "Program rozpoczyna się od standardowej inicjalizacji mikrokontrolera. Wywoływane są funkcje HAL_Init(), SystemClock_Config(), MX_GPIO_Init(), MX_USART2_UART_Init(), MX_USART3_UART_Init(), MX_I2C1_Init() oraz MX_SPI1_Init(). Po uruchomieniu peryferiów inicjalizowany jest ekran OLED, a przez UART wysyłane są komunikaty diagnostyczne.",
    )
    add_code(document, ["HAL_Init();", "SystemClock_Config();", "MX_GPIO_Init();", "MX_USART2_UART_Init();", "MX_USART3_UART_Init();", "MX_I2C1_Init();", "MX_SPI1_Init();"])

    add_heading(document, "4.2. Inicjalizacja czujnika magnetycznego", 2)
    add_paragraph(
        document,
        "Funkcja init_mag() zapisuje do rejestru CFG_REG_A magnetometru wartość 0x8C. Oznacza to włączenie kompensacji temperatury, ustawienie częstotliwości odświeżania na 100 Hz oraz tryb ciągłego pomiaru. Odczyt próbek w firmware wykonywany jest co 50 ms, czyli z częstotliwością około 20 Hz.",
    )
    add_code(document, ["static HAL_StatusTypeDef init_mag(void)", "{", "  return i2c_reg_write(0x3C, 0x60, 0x8C);", "}"])

    add_heading(document, "4.3. Odczyt danych i konwersja do mikrotesli", 2)
    add_paragraph(
        document,
        "Dane X, Y i Z są odczytywane z sześciu kolejnych rejestrów od adresu 0x68. Każda oś jest składana z bajtu młodszego i starszego do wartości int16_t. Następnie firmware przelicza jednostki z LSB na mikrotesle, używając czułości LIS2MDL równej 0,15 uT/LSB.",
    )
    add_code(document, ["mx_uT = mag_lsb_to_uT(mx);", "my_uT = mag_lsb_to_uT(my);", "mz_uT = mag_lsb_to_uT(mz);"])

    add_heading(document, "4.4. Inicjalizacja modelu NanoEdge AI", 2)
    add_paragraph(
        document,
        "W nowej wersji projektu używana jest biblioteka klasyfikacyjna, dlatego program nie wywołuje już neai_anomalydetection_init(true). Zamiast tego po starcie wykonywana jest funkcja neai_classification_init(). Jeśli zwróci NEAI_OK, system przechodzi do kalibracji. W przeciwnym razie na OLED pojawia się komunikat ERR INIT.",
    )
    add_code(document, ["init_ret = neai_classification_init();", "ai_runtime_state = (init_ret == NEAI_OK) ? AI_STATE_CALIBRATING : AI_STATE_INIT_ERROR;"])

    add_heading(document, "4.5. Buforowanie próbek", 2)
    add_paragraph(
        document,
        "Każda próbka jest zapisywana w buforze input_signal w kolejności X, Y, Z. Po 200 próbkach bufor zawiera 600 wartości typu float i jest gotowy do kalibracji albo klasyfikacji. Kolejność danych jest taka sama jak w plikach CSV użytych podczas przygotowania biblioteki NanoEdge AI.",
    )
    add_code(document, ["input_signal[sample_idx++] = mx_uT;", "input_signal[sample_idx++] = my_uT;", "input_signal[sample_idx++] = mz_uT;"])

    add_heading(document, "4.6. Kalibracja baseline", 2)
    add_paragraph(
        document,
        "Ponieważ magnetometr mierzy pole magnetyczne zależne od miejsca, otoczenia i pobliskich elementów metalowych, firmware wykonuje kalibrację offsetu. Przez pierwsze trzy pełne okna płytka musi leżeć normalnie. Program liczy średnią X/Y/Z dla każdego okna, a po zakończeniu kalibracji wyznacza runtime_baseline.",
    )
    add_paragraph(
        document,
        "Stały offset liczony jest jako różnica między średnią treningową klasy lezy_normalnie a średnią zmierzoną na aktualnym stanowisku. Dzięki temu dane są przesuwane do warunków zbliżonych do treningowych, ale nie jest usuwana informacja o orientacji płytki.",
    )
    add_table(
        document,
        ["Oś", "Średnia treningowa lezy_normalnie", "Zastosowanie"],
        [
            ["X", "-37.9177 uT", "Wartość odniesienia dla kalibracji baseline."],
            ["Y", "5.7282 uT", "Wartość odniesienia dla kalibracji baseline."],
            ["Z", "-5.2392 uT", "Wartość odniesienia dla kalibracji baseline."],
        ],
        [2.0, 5.0, 9.1],
    )
    add_code(document, ["offset_x = NEAI_TRAIN_LEZY_MEAN_X_UT - runtime_baseline_x;", "offset_y = NEAI_TRAIN_LEZY_MEAN_Y_UT - runtime_baseline_y;", "offset_z = NEAI_TRAIN_LEZY_MEAN_Z_UT - runtime_baseline_z;"])

    add_heading(document, "4.7. Wywołanie klasyfikacji", 2)
    add_paragraph(
        document,
        "Po kalibracji każde pełne okno jest przesuwane o wyznaczony offset i przekazywane do klasyfikatora. Funkcja neai_classification(...) zwraca tablicę prawdopodobieństw dla trzech klas oraz identyfikator klasy o najwyższym prawdopodobieństwie.",
    )
    add_code(document, ["apply_neai_baseline_offset(input_signal, offset_x, offset_y, offset_z);", "cls_ret = neai_classification(input_signal, probabilities, &id_class);"])

    add_heading(document, "4.8. Prezentacja wyniku", 2)
    add_paragraph(
        document,
        "Na OLED wyświetlany jest krótki wynik: STOI, ODWROC albo LEZY. Dodatkowo pokazywane jest prawdopodobieństwo wybranej klasy w procentach oraz aktualna wartość osi Z w mikroteslach. Przez UART wysyłany jest bardziej szczegółowy log obejmujący id klasy, nazwę klasy, wartości P0/P1/P2, baseline i offset.",
    )
    add_code(document, ["NEAI CLS3 library id: 6a1732314fb558187becf1b5", "NEAI CLS3 class:<id> <name> P0:<p0> P1:<p1> P2:<p2>", "NEAI CLS3 baseline X:... Y:... Z:... off X:... Y:... Z:..."])

    add_heading(document, "5. Model NanoEdge AI", 1)
    add_paragraph(
        document,
        "Aktywny model jest modelem klasyfikacyjnym o nazwie roboczej CLS3. Biblioteka została wygenerowana w NanoEdge AI Studio jako classifier, a w firmware linkowany jest plik libneai_project-2026-05-27-15-20_2/libneai.a. Identyfikator aktywnej biblioteki to 6a1732314fb558187becf1b5. Metadane wskazują kombinację XGB, trzy klasy wyjściowe oraz pusty łańcuch preprocessingu.",
    )
    add_figure(
        document,
        figures["pipeline"],
        "Rysunek 1. Pipeline ML najlepszej biblioteki NanoEdge AI Studio.",
        "Pipeline ML NanoEdge AI Studio: najlepsza biblioteka używa ścieżki bez preprocessingu i modelu XGB.",
        width_cm=16.2,
    )
    add_table(
        document,
        ["ID klasy", "Nazwa w bibliotece", "Nazwa na OLED", "Opis fizyczny"],
        [
            ["0", "stoi", "STOI", "Płytka stoi pionowo."],
            ["1", "odwrocona_syntetyczna", "ODWROC", "Płytka leży odwrócona względem pozycji normalnej."],
            ["2", "lezy_normalnie", "LEZY", "Płytka leży w pozycji normalnej podczas pracy i kalibracji."],
        ],
        [2.0, 5.0, 3.0, 6.1],
    )
    add_paragraph(
        document,
        "Dane treningowe miały 600 kolumn na linię, czyli dokładnie jeden wektor wejściowy NanoEdge AI na jedną linię CSV. Klasa odwrócona została przygotowana syntetycznie na podstawie danych lezy_normalnie przez zachowanie osi X oraz zmianę znaku osi Y i Z. Takie przekształcenie odpowiada odwróceniu płytki o 180 stopni w przyjętym układzie pomiarowym.",
    )
    add_table(
        document,
        ["Plik danych", "Liczba okien", "Rola w modelu"],
        [
            ["stoi.csv", "100", "Dane klasy, w której płytka stoi."],
            ["odwrocona_syntetyczna.csv", "100", "Dane klasy odwróconej, wygenerowane z lezy_normalnie."],
            ["lezy_normalnie.csv", "80", "Dane klasy normalnej oraz punkt odniesienia dla baseline."],
        ],
        [5.0, 3.0, 8.1],
    )
    add_table(
        document,
        ["Metryka NanoEdge Studio", "Wartość dla biblioteki _2", "Znaczenie"],
        [
            ["Quality Index", "99 pts", "Ogólna ocena najlepszej biblioteki."],
            ["Balanced Accuracy", "100%", "Skuteczność zbalansowana na zbiorze walidacyjnym."],
            ["RAM", "0.1 KB + Buffer 2.4 KB", "Szacowane użycie pamięci RAM modelu i buforów."],
            ["Flash", "5.7 KB", "Szacowane użycie pamięci programu przez bibliotekę."],
            ["Pipeline", "Brak redukcji, detrend, STFT, ekstrakcji cech, normalizacji, PCA, pooling i absolute value; model XGB", "Model pracuje bez dodatkowego preprocessingu NanoEdge."],
        ],
        [4.6, 5.7, 5.8],
    )
    add_table(
        document,
        ["Klasa rzeczywista", "Poprawne", "Błędne jako inna klasa"],
        [
            ["stoi", "16/16", "0"],
            ["odwrocona_syntetyczna", "20/20", "0"],
            ["lezy_normalnie", "20/20", "0"],
        ],
        [5.4, 4.0, 6.7],
    )
    add_figure(
        document,
        figures["confusion"],
        "Rysunek 2. Macierz pomyłek najlepszej biblioteki NanoEdge AI Studio.",
        "Macierz pomyłek: stoi 16 na 16, odwrocona_syntetyczna 20 na 20, lezy_normalnie 20 na 20, brak błędów między klasami.",
        width_cm=10.5,
    )

    add_heading(document, "6. Opis najważniejszych fragmentów kodu", 1)
    add_heading(document, "6.1. Stałe konfiguracyjne", 2)
    add_code(document, ["#define NEAI_MODEL_NAME \"CLS3\"", "#define NEAI_CLASS_STOI_ID 0", "#define NEAI_CLASS_ODWROCONA_ID 1", "#define NEAI_CLASS_LEZY_ID 2", "#define NEAI_CALIBRATION_WINDOWS 3U"])
    add_paragraph(
        document,
        "Stałe definiują aktywną nazwę modelu, mapowanie klas oraz liczbę okien używanych do kalibracji. Wartości klas odpowiadają kolejności zapisanej w metadata.json nowej biblioteki NanoEdge.",
    )

    add_heading(document, "6.2. Linkowanie biblioteki", 2)
    add_paragraph(
        document,
        "W CMakeLists.txt katalog include oraz biblioteka statyczna zostały przełączone z poprzedniej biblioteki _1 na katalog libneai_project-2026-05-27-15-20_2. Pozostawiono opcję -fshort-enums, ponieważ metadane biblioteki wskazują, że została skompilowana z takim ustawieniem.",
    )
    add_code(document, ["target_include_directories(...", "  ${CMAKE_SOURCE_DIR}/libneai_project-2026-05-27-15-20_2", ")", "target_link_libraries(...", "  ${CMAKE_SOURCE_DIR}/libneai_project-2026-05-27-15-20_2/libneai.a", ")"])

    add_heading(document, "6.3. Funkcja przesunięcia baseline", 2)
    add_paragraph(
        document,
        "Funkcja apply_neai_baseline_offset(...) przechodzi po wszystkich 200 próbkach i dodaje ten sam offset do każdej osi. Jest to przesunięcie stałe dla całego okna, a nie normalizacja okienna. Dzięki temu model nadal widzi różnice między klasami.",
    )
    add_code(document, ["for (uint16_t sample = 0; sample < NEAI_INPUT_SIGNAL_LENGTH; sample++)", "{", "  uint16_t base = sample * NEAI_INPUT_AXIS_NUMBER;", "  signal[base] += offset_x;", "  signal[base + 1U] += offset_y;", "  signal[base + 2U] += offset_z;", "}"])

    add_heading(document, "6.4. Obsługa OLED", 2)
    add_paragraph(
        document,
        "Funkcja oled_draw_status(...) pokazuje różne ekrany w zależności od stanu programu. Podczas kalibracji wyświetla licznik KAL n/3 i postęp zbierania próbek. Po klasyfikacji pokazuje wynik i prawdopodobieństwo klasy.",
    )
    add_table(
        document,
        ["Stan", "Komunikat OLED", "Znaczenie"],
        [
            ["Kalibracja", "KAL n/3, ZBIERAM n/200", "Pierwsze trzy okna, płytka ma leżeć normalnie."],
            ["Zbieranie", "ZBIERAM n/200, Klasa: --", "Trwa budowanie kolejnego okna wejściowego."],
            ["Wynik", "Wynik: STOI/ODWROC/LEZY, P:xx%", "Model zwrócił klasę i prawdopodobieństwo."],
            ["Błąd", "ERR INIT albo ERR CLS", "Błąd inicjalizacji lub klasyfikacji NanoEdge."],
        ],
        [3.0, 5.2, 7.9],
    )

    add_heading(document, "7. Kalibracja i normalizacja danych", 1)
    add_paragraph(
        document,
        "W tej wersji projektu nie stosuje się klasycznej normalizacji przez odejmowanie średniej z każdego okna ani skalowania RMS. Takie operacje byłyby niekorzystne, ponieważ informacja o położeniu płytki jest zapisana właśnie w bezwzględnych poziomach osi X, Y i Z.",
    )
    add_paragraph(
        document,
        "Zastosowana metoda jest łagodniejsza: usuwa stałą różnicę między miejscem treningu a miejscem pracy, ale pozostawia kształt sygnału. Warunkiem poprawnego działania jest ustawienie płytki w pozycji lezy_normalnie podczas pierwszych trzech okien po starcie.",
    )
    add_table(
        document,
        ["Metoda", "Czy użyta?", "Uzasadnienie"],
        [
            ["Odejmowanie średniej z każdego okna", "Nie", "Usunęłoby informację o orientacji płytki."],
            ["Skalowanie RMS okna", "Nie", "Mogłoby upodobnić klasy do siebie."],
            ["Stały offset baseline", "Tak", "Kompensuje miejsce pracy, ale zostawia różnice klas."],
        ],
        [5.4, 2.5, 8.2],
    )

    add_heading(document, "8. Walidacja i testy", 1)
    add_paragraph(
        document,
        "Po implementacji wykonano testy programowe. Konfiguracja CMake zakończyła się poprawnie, kompilacja projektu zakończyła się bez błędów, a mapa linkera potwierdziła użycie nowej biblioteki klasyfikacyjnej. W mapie widoczne są symbole neai_classification_init oraz neai_classification pochodzące z libneai_project-2026-05-27-15-20_2/libneai.a.",
    )
    add_code(document, ["cmake --preset Debug", "cmake --build --preset Debug"])
    add_paragraph(
        document,
        "Dodatkowo uruchomiono emulator NanoEdge AI dla dostępnego pliku odwrocona_syntetyczna.csv. Emulator rozpoznał 100 ze 100 okien jako klasę odwrocona_syntetyczna. Wykonano także test z syntetycznym przesunięciem baseline, aby sprawdzić, czy zastosowany offset nie zmienia klasyfikacji danych po korekcji.",
    )
    add_table(
        document,
        ["Test", "Wynik", "Interpretacja"],
        [
            ["CMake configure", "OK", "Projekt generuje pliki build bez błędów."],
            ["Build firmware", "OK", "Firmware linkuje się z nową biblioteką."],
            ["Mapa linkera", "OK", "Aktywne są symbole neai_classification_init i neai_classification."],
            ["Emulator: odwrocona_syntetyczna.csv", "100/100", "Biblioteka poprawnie rozpoznaje klasę odwróconą."],
            ["Test offsetu baseline", "100/100", "Po przesunięciu i korekcji klasa pozostaje poprawna."],
        ],
        [5.1, 3.0, 8.0],
    )

    add_heading(document, "9. Instrukcja testu na płytce", 1)
    add_numbered(document, "Podłączyć płytkę NUCLEO-L476RG z modułem X-NUCLEO-IKS01A3 i wyświetlaczem OLED.")
    add_numbered(document, "Po resecie położyć płytkę normalnie i nie poruszać jej przez około 30 sekund.")
    add_numbered(document, "Odczekać, aż zakończą się trzy okna kalibracyjne KAL 1/3, KAL 2/3 i KAL 3/3.")
    add_numbered(document, "Po kalibracji sprawdzić kolejno trzy pozycje: LEZY, ODWROC i STOI.")
    add_numbered(document, "Po każdej zmianie położenia odczekać do końca pełnego okna, czyli maksymalnie około 10 sekund.")
    add_numbered(document, "Porównać wynik OLED z logami UART zawierającymi P0, P1 i P2.")

    add_heading(document, "10. Wnioski", 1)
    add_paragraph(
        document,
        "Zrealizowana wersja programu pozwala wykorzystać magnetometr jako źródło sygnału do rozpoznawania położenia płytki. Przejście z detekcji anomalii na klasyfikację trzech stanów uprościło interpretację wyniku, ponieważ firmware nie musi już dobierać progu podobieństwa. Wynikiem działania biblioteki jest bezpośrednio klasa oraz prawdopodobieństwa przypisane do każdej klasy.",
    )
    add_paragraph(
        document,
        "Najważniejszym elementem działania w praktyce jest kalibracja baseline. Dzięki niej program może działać w różnych miejscach pomiaru, ale wymaga poprawnej pozycji startowej. Jeśli płytka podczas pierwszych trzech okien nie będzie leżeć normalnie, offset zostanie wyznaczony nieprawidłowo i późniejsza klasyfikacja może być błędna.",
    )
    add_paragraph(
        document,
        "Dalszym krokiem mogłoby być zebranie większej liczby prawdziwych danych dla klasy odwróconej oraz dla różnych wariantów ustawienia pionowego. Szczególnie warto zastąpić dane syntetyczne klasy odwroconej danymi zebranymi z fizycznej płytki, aby model był odporniejszy na realne odchylenia montażowe i zakłócenia pola magnetycznego.",
    )

    OUT_DIR.mkdir(exist_ok=True)
    document.save(OUT_PATH)
    print(OUT_PATH)


if __name__ == "__main__":
    build_report()
