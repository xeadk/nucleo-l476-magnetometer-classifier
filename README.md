# Magnetometr – klasyfikacja położenia płytki (STM32 + NanoEdge AI)

System wbudowany na STM32, który na podstawie odczytów magnetometru **LIS2MDL**
rozpoznaje położenie płytki i przypisuje je do jednej z trzech klas:

| Wynik na OLED | Klasa | Opis |
|---------------|-------|------|
| `STOI`   | `stoi`                  | płytka stoi pionowo |
| `LEZY`   | `lezy_normalnie`        | płytka leży w pozycji normalnej |
| `ODWROC` | `odwrocona_syntetyczna` | płytka leży odwrócona (180°) |

Klasyfikacji dokonuje statycznie linkowana biblioteka **NanoEdge AI Studio**
(model **CLS3**, klasyfikator XGB, 3 klasy). Uczenie odbywa się offline w
NanoEdge AI Studio – mikrokontroler wykonuje wyłącznie inferencję.

> Projekt zaliczeniowy na przedmiot *Sieci neuronowe w systemach wbudowanych*.
> Autorzy: **Patryk Gąsowski, Adam Kopystecki**.

## Sprzęt

- **Płytka:** STM32 Nucleo-64 **NUCLEO-L476RG** (Cortex-M4F, 80 MHz)
- **Czujnik:** magnetometr **LIS2MDL** (moduł X-NUCLEO-IKS01A3) na I²C, adres `0x3C` (8-bit)
- **Wyświetlacz:** OLED 128×64, kontroler **SSD1309** (zgodny z SSD1306), tryb **SPI**
- Diagnostyka po **UART**, 115200 baud

### Mapa wyprowadzeń

| Funkcja | Piny | Uwagi |
|---------|------|-------|
| I²C1 (magnetometr) | `PB8`=SCL, `PB9`=SDA | AF4, open-drain + pull-up (Arduino D15/D14) |
| SPI1 (OLED)        | `PA5`=SCK, `PA6`=MISO, `PA7`=MOSI | AF5 |
| OLED sterowanie    | CS=`PB6`, DC=`PC7`, RESET=`PA9` | GPIO |
| USART2             | `PA2`=TX, `PA3`=RX | wirtualny COM przez ST-Link |
| USART3             | `PB10`=TX, `PB11`=RX | złącze Morpho |
| Przycisk B1        | `PC13` | EXTI (nieużywany w pętli) |

> Na magistrali I²C1 obecne są też układy **SX1509** (`0x3E`) i **INA** (`0x40`) –
> pozostałość po wcześniejszym projekcie testowym. Firmware jedynie je odpytuje
> i jest odporny na ich brak; nie mają wpływu na klasyfikację.

## Zasada działania

1. Odczyt X/Y/Z magnetometru co **50 ms** (~20 Hz), przeliczenie LSB → µT (0,15 µT/LSB).
2. Budowa okna pomiarowego: **200 próbek × 3 osie = 600 wartości `float`**
   (dokładnie format wektora wejściowego NanoEdge AI). Jedno okno ≈ 10 s.
3. **Kalibracja baseline** – pierwsze 3 okna; płytka musi leżeć normalnie.
   Wyznaczany jest stały offset względem treningowej średniej klasy `lezy_normalnie`
   (X = −37,92, Y = 5,73, Z = −5,24 µT).
4. Kolejne okna: zastosowanie offsetu i wywołanie `neai_classification(...)`.
5. Prezentacja wyniku na OLED (klasa + prawdopodobieństwo + oś Z) oraz pełny log po UART.

Offset jest **stały dla całego okna** (nie normalizacja okienna) – kompensuje
miejsce pomiaru, ale zachowuje informację o orientacji zapisaną w bezwzględnych
poziomach osi.

## Struktura

```
.
├── Core/
│   ├── Inc/                          # naglowki (ssd1306_conf.h – piny OLED, sx1509.h – adresy I2C)
│   └── Src/main.c                    # całe firmware (akwizycja, kalibracja, AI, OLED, UART)
├── Drivers/                          # STM32 HAL + CMSIS (generowane)
├── libneai_project-...-_2/           # AKTYWNA biblioteka NanoEdge (model CLS3) – linkowana
├── libneai_project-...-_1/, MML/, ZSM/, ZSM2/   # starsze / alternatywne biblioteki (nielinkowane)
├── cmake/                            # toolchain ARM + presety CMake
├── tools/                            # skrypty pomocnicze (generowanie CSV i raportu)
├── odwrocona_syntetyczna.csv         # dane klasy odwróconej (syntetyczne)
├── CMakeLists.txt
├── CMakePresets.json
├── testowy.ioc                       # konfiguracja STM32CubeMX
└── STM32L476RGTX_FLASH.ld            # skrypt linkera
```

Aktywna biblioteka: `libneai_project-2026-05-27-15-20_2/libneai.a`
(library id `6a1732314fb558187becf1b5`). W `CMakeLists.txt` pozostawione jest
`-fshort-enums`, ponieważ z taką flagą wygenerowano metadane biblioteki.

## Budowanie i wgrywanie

Projekt otwiera się w **STM32CubeIDE** lub buduje przez CMake (toolchain ARM):

```bash
cmake --preset Debug
cmake --build --preset Debug
```

Wynikowy plik `.elf`/`.hex` wgrywa się na płytkę przez ST-Link.

## Dane treningowe

Jeden wiersz CSV = jedno okno = 600 kolumn (200 próbek × X,Y,Z), separator `;`.
Klasa `odwrocona` została wygenerowana syntetycznie z danych `lezy_normalnie`
przez zachowanie osi X oraz zmianę znaku osi Y i Z (odpowiednik obrotu o 180°).

W tym repozytorium znajduje się `odwrocona_syntetyczna.csv`. Komplet danych
treningowych (`stoi.csv`, `lezy_normalnie.csv`) oraz datasheety czujnika i
wyświetlacza są w nadrzędnym katalogu projektu, poza tym repozytorium.
