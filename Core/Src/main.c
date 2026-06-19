/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file           : main.c
  * @brief          : Main program body
  ******************************************************************************
  * @attention
  *
  * Copyright (c) 2024 STMicroelectronics.
  * All rights reserved.
  *
  * This software is licensed under terms that can be found in the LICENSE file
  * in the root directory of this software component.
  * If no LICENSE file comes with this software, it is provided AS-IS.
  *
  ******************************************************************************
  */
/* USER CODE END Header */
/* Includes ------------------------------------------------------------------*/
#include "main.h"

/* Private includes ----------------------------------------------------------*/
/* USER CODE BEGIN Includes */

#include <stdio.h>
#include <string.h>
#include <math.h>
#include "sx1509.h"
#include "ssd1306.h"
#include "ssd1306_fonts.h"
#include "NanoEdgeAI.h"

/* USER CODE END Includes */

/* Private typedef -----------------------------------------------------------*/
/* USER CODE BEGIN PTD */

/* USER CODE END PTD */

/* Private define ------------------------------------------------------------*/
/* USER CODE BEGIN PD */

/* USER CODE END PD */

/* Private macro -------------------------------------------------------------*/
/* USER CODE BEGIN PM */

/* USER CODE END PM */

/* Private variables ---------------------------------------------------------*/
I2C_HandleTypeDef hi2c1;

SPI_HandleTypeDef hspi1;

UART_HandleTypeDef huart2;
UART_HandleTypeDef huart3;

/* USER CODE BEGIN PV */

/* USER CODE END PV */

/* Private function prototypes -----------------------------------------------*/
void SystemClock_Config(void);
static void MX_GPIO_Init(void);
static void MX_USART2_UART_Init(void);
static void MX_USART3_UART_Init(void);
static void MX_I2C1_Init(void);
static void MX_SPI1_Init(void);
/* USER CODE BEGIN PFP */

static HAL_StatusTypeDef i2c_reg_write(uint16_t addr, uint8_t reg, uint8_t value);
static HAL_StatusTypeDef i2c_reg_read(uint16_t addr, uint8_t reg, uint8_t *data, uint16_t len);
static void uart_send_all(const char *msg);
static void i2c1_recover(void);
static void i2c_scan_log(void);
static HAL_StatusTypeDef init_mag(void);
static HAL_StatusTypeDef read_mag_xyz(int16_t *x, int16_t *y, int16_t *z);
static float mag_lsb_to_uT(int16_t raw);
static float clamp_f(float v, float lo, float hi);
static void compute_neai_window_mean(const float *signal, float *mean_x, float *mean_y, float *mean_z);
static void apply_neai_baseline_offset(float *signal, float offset_x, float offset_y, float offset_z);
static const char *neai_class_label(int id_class);
static const char *neai_class_short_label(int id_class);
static uint8_t probability_to_percent(float probability);
static void fmt_uT(char *out, size_t out_size, float value_uT);
static void format_uT_line(char *line, size_t line_size, const char *prefix, float value_uT);
static void oled_draw_status(uint8_t runtime_state, float x_uT, float y_uT, float z_uT, int id_class, uint8_t class_probability, uint16_t collected_samples, uint8_t calibration_count, enum neai_state neai_error);

/* USER CODE END PFP */

/* Private user code ---------------------------------------------------------*/
/* USER CODE BEGIN 0 */

#define NEAI_MODEL_NAME "CLS3"
#define NEAI_SAMPLE_PERIOD_MS 50U
#define NEAI_TOTAL_INPUT_VALUES (NEAI_INPUT_SIGNAL_LENGTH * NEAI_INPUT_AXIS_NUMBER)
#define NEAI_CLASS_STOI_ID 0
#define NEAI_CLASS_ODWROCONA_ID 1
#define NEAI_CLASS_LEZY_ID 2
#define NEAI_TRAIN_LEZY_MEAN_X_UT -37.9177f
#define NEAI_TRAIN_LEZY_MEAN_Y_UT 5.7282f
#define NEAI_TRAIN_LEZY_MEAN_Z_UT -5.2392f
#define NEAI_CALIBRATION_WINDOWS 3U

enum
{
  AI_STATE_COLLECTING = 0,
  AI_STATE_CALIBRATING,
  AI_STATE_READY,
  AI_STATE_INIT_ERROR,
  AI_STATE_CLASSIFY_ERROR
};

static uint16_t readWordINA(uint8_t reg)
{
	uint8_t buf[2] = {0};
	if (HAL_I2C_Mem_Read(&SX1509_I2C_PORT, INAAddress, reg, I2C_MEMADD_SIZE_8BIT, buf, 2, i2CTimeout) == HAL_OK)
	{
		uint16_t tmp = buf[0];
		tmp <<= 8;
		tmp |= buf[1];
		return tmp;
	}
	return 0xFFFF;
}

static HAL_StatusTypeDef i2c_reg_write(uint16_t addr, uint8_t reg, uint8_t value)
{
  return HAL_I2C_Mem_Write(&hi2c1, addr, reg, I2C_MEMADD_SIZE_8BIT, &value, 1, 100);
}

static HAL_StatusTypeDef i2c_reg_read(uint16_t addr, uint8_t reg, uint8_t *data, uint16_t len)
{
  return HAL_I2C_Mem_Read(&hi2c1, addr, reg, I2C_MEMADD_SIZE_8BIT, data, len, 100);
}

static void uart_send_all(const char *msg)
{
  HAL_UART_Transmit(&huart2, (uint8_t *)msg, (uint16_t)strlen(msg), 100);
  HAL_UART_Transmit(&huart3, (uint8_t *)msg, (uint16_t)strlen(msg), 100);
}

static void i2c1_recover(void)
{
  HAL_I2C_DeInit(&hi2c1);
  __HAL_RCC_I2C1_FORCE_RESET();
  HAL_Delay(1);
  __HAL_RCC_I2C1_RELEASE_RESET();
  HAL_Delay(1);
  MX_I2C1_Init();
}

static void i2c_scan_log(void)
{
  char msg[40];
  uint16_t addr8;

  uart_send_all("I2C scan start\r\n");
  for (addr8 = 0x02; addr8 < 0xFE; addr8 += 2)
  {
    if (HAL_I2C_IsDeviceReady(&hi2c1, addr8, 1, 5) == HAL_OK)
    {
      snprintf(msg, sizeof(msg), "I2C dev: 0x%02X\r\n", addr8 >> 1);
      uart_send_all(msg);
    }
  }
  uart_send_all("I2C scan end\r\n");
}

static HAL_StatusTypeDef init_mag(void)
{
  /* LIS2MDL CFG_REG_A (0x60): COMP_TEMP_EN (0x80) | ODR=100Hz (0x0C) | continuous mode (0x00) */
  return i2c_reg_write(0x3C, 0x60, 0x8C);
}

static HAL_StatusTypeDef read_mag_xyz(int16_t *x, int16_t *y, int16_t *z)
{
  uint8_t buf[6] = {0};

  /* LIS2MDL OUTX_L_REG is 0x68 */
  if (i2c_reg_read(0x3C, 0x68, buf, 6) != HAL_OK)
  {
    return HAL_ERROR;
  }

  *x = (int16_t)(((uint16_t)buf[1] << 8) | buf[0]);
  *y = (int16_t)(((uint16_t)buf[3] << 8) | buf[2]);
  *z = (int16_t)(((uint16_t)buf[5] << 8) | buf[4]);
  return HAL_OK;
}

static float mag_lsb_to_uT(int16_t raw)
{
  /* LIS2MDL sensitivity is 1.5 mG/LSB = 0.15 uT/LSB */
  return (float)raw * 0.15f;
}

static float clamp_f(float v, float lo, float hi)
{
  if (v < lo)
  {
    return lo;
  }
  if (v > hi)
  {
    return hi;
  }
  return v;
}

static void compute_neai_window_mean(const float *signal, float *mean_x, float *mean_y, float *mean_z)
{
  float sum_x = 0.0f;
  float sum_y = 0.0f;
  float sum_z = 0.0f;

  for (uint16_t sample = 0; sample < NEAI_INPUT_SIGNAL_LENGTH; sample++)
  {
    uint16_t base = (uint16_t)(sample * NEAI_INPUT_AXIS_NUMBER);
    sum_x += signal[base];
    sum_y += signal[base + 1U];
    sum_z += signal[base + 2U];
  }

  *mean_x = sum_x / (float)NEAI_INPUT_SIGNAL_LENGTH;
  *mean_y = sum_y / (float)NEAI_INPUT_SIGNAL_LENGTH;
  *mean_z = sum_z / (float)NEAI_INPUT_SIGNAL_LENGTH;
}

static void apply_neai_baseline_offset(float *signal, float offset_x, float offset_y, float offset_z)
{
  for (uint16_t sample = 0; sample < NEAI_INPUT_SIGNAL_LENGTH; sample++)
  {
    uint16_t base = (uint16_t)(sample * NEAI_INPUT_AXIS_NUMBER);
    signal[base] += offset_x;
    signal[base + 1U] += offset_y;
    signal[base + 2U] += offset_z;
  }
}

static const char *neai_class_label(int id_class)
{
  switch (id_class)
  {
    case NEAI_CLASS_STOI_ID:
      return "stoi";
    case NEAI_CLASS_ODWROCONA_ID:
      return "odwrocona_syntetyczna";
    case NEAI_CLASS_LEZY_ID:
      return "lezy_normalnie";
    default:
      return "unknown";
  }
}

static const char *neai_class_short_label(int id_class)
{
  switch (id_class)
  {
    case NEAI_CLASS_STOI_ID:
      return "STOI";
    case NEAI_CLASS_ODWROCONA_ID:
      return "ODWROC";
    case NEAI_CLASS_LEZY_ID:
      return "LEZY";
    default:
      return "UNK";
  }
}

static uint8_t probability_to_percent(float probability)
{
  if (probability <= 0.0f)
  {
    return 0U;
  }
  if (probability >= 1.0f)
  {
    return 100U;
  }

  return (uint8_t)((probability * 100.0f) + 0.5f);
}

/* Formatuje warto w uT jako tekst ze znakiem i dwoma miejscami po przecinku
   (np. "-37.91"). Uywane zamiast %f, poniewa firmware linkuje newlib-nano,
   ktory domylnie nie obsluguje liczb zmiennoprzecinkowych w printf/snprintf.
   Osobny znak "-" jest potrzebny, bo dla wartoci z przedzialu (-1, 0) czc
   calkowita (int)value_uT wynosi 0 i gubi znak. */
static void fmt_uT(char *out, size_t out_size, float value_uT)
{
  int whole = (int)value_uT;
  int frac = (int)(value_uT < 0.0f ? -value_uT * 100.0f : value_uT * 100.0f) % 100;
  const char *sign = (value_uT < 0.0f && whole == 0) ? "-" : "";

  snprintf(out, out_size, "%s%d.%02d", sign, whole, frac);
}

static void format_uT_line(char *line, size_t line_size, const char *prefix, float value_uT)
{
  char value[16];

  fmt_uT(value, sizeof(value), value_uT);
  snprintf(line, line_size, "%s%s uT", prefix, value);
}

static void oled_draw_xy_marker(float x_uT, float y_uT)
{
  const float disp_limit_uT = 100.0f; /* 100 uT range for drawing */
  const uint8_t box_x0 = 100;
  const uint8_t box_y0 = 46;
  const uint8_t box_x1 = 127;
  const uint8_t box_y1 = 63;
  const uint8_t cx = (uint8_t)((box_x0 + box_x1) / 2);
  const uint8_t cy = (uint8_t)((box_y0 + box_y1) / 2);
  float x_clamped = clamp_f(x_uT, -disp_limit_uT, disp_limit_uT);
  float y_clamped = clamp_f(y_uT, -disp_limit_uT, disp_limit_uT);
  int32_t px = cx + (int32_t)(x_clamped * (float)((int32_t)box_x1 - (int32_t)box_x0 - 2) / (2.0f * disp_limit_uT));
  int32_t py = cy - (int32_t)(y_clamped * (float)((int32_t)box_y1 - (int32_t)box_y0 - 2) / (2.0f * disp_limit_uT));

  ssd1306_DrawRectangle(box_x0, box_y0, box_x1, box_y1, White);
  ssd1306_DrawPixel(cx, cy, White);
  ssd1306_DrawPixel(cx - 1, cy, White);
  ssd1306_DrawPixel(cx + 1, cy, White);
  ssd1306_DrawPixel(cx, cy - 1, White);
  ssd1306_DrawPixel(cx, cy + 1, White);

  ssd1306_DrawPixel((uint8_t)px, (uint8_t)py, White);
  ssd1306_DrawPixel((uint8_t)px + 1, (uint8_t)py, White);
  ssd1306_DrawPixel((uint8_t)px, (uint8_t)py + 1, White);
  ssd1306_DrawPixel((uint8_t)px + 1, (uint8_t)py + 1, White);
}

static void oled_draw_status(uint8_t runtime_state, float x_uT, float y_uT, float z_uT, int id_class, uint8_t class_probability, uint16_t collected_samples, uint8_t calibration_count, enum neai_state neai_error)
{
  char line[32];

  ssd1306_Fill(Black);

  snprintf(line, sizeof(line), "Model: %s", NEAI_MODEL_NAME);
  ssd1306_SetCursor(0, 0);
  ssd1306_WriteString(line, Font_7x10, White);

  if (runtime_state == AI_STATE_COLLECTING)
  {
    snprintf(line, sizeof(line), "ZBIERAM %u/%u", (unsigned int)collected_samples, (unsigned int)NEAI_INPUT_SIGNAL_LENGTH);
    ssd1306_SetCursor(0, 12);
    ssd1306_WriteString(line, Font_7x10, White);
    ssd1306_SetCursor(0, 24);
    ssd1306_WriteString("Klasa: --", Font_7x10, White);
  }
  else if (runtime_state == AI_STATE_CALIBRATING)
  {
    snprintf(line, sizeof(line), "KAL %u/%u",
             (unsigned int)calibration_count,
             (unsigned int)NEAI_CALIBRATION_WINDOWS);
    ssd1306_SetCursor(0, 12);
    ssd1306_WriteString(line, Font_7x10, White);
    snprintf(line, sizeof(line), "ZBIERAM %u/%u", (unsigned int)collected_samples, (unsigned int)NEAI_INPUT_SIGNAL_LENGTH);
    ssd1306_SetCursor(0, 24);
    ssd1306_WriteString(line, Font_7x10, White);
  }
  else if (runtime_state == AI_STATE_INIT_ERROR)
  {
    ssd1306_SetCursor(0, 12);
    ssd1306_WriteString("Wynik: ERR INIT", Font_7x10, White);
    snprintf(line, sizeof(line), "Kod: %d", neai_error);
    ssd1306_SetCursor(0, 24);
    ssd1306_WriteString(line, Font_7x10, White);
  }
  else if (runtime_state == AI_STATE_CLASSIFY_ERROR)
  {
    ssd1306_SetCursor(0, 12);
    ssd1306_WriteString("Wynik: ERR CLS", Font_7x10, White);
    snprintf(line, sizeof(line), "Kod: %d", neai_error);
    ssd1306_SetCursor(0, 24);
    ssd1306_WriteString(line, Font_7x10, White);
  }
  else
  {
    snprintf(line, sizeof(line), "Wynik: %s", neai_class_short_label(id_class));
    ssd1306_SetCursor(0, 12);
    ssd1306_WriteString(line, Font_7x10, White);

    snprintf(line, sizeof(line), "P:%u%%", (unsigned int)class_probability);
    ssd1306_SetCursor(0, 24);
    ssd1306_WriteString(line, Font_7x10, White);
  }

  format_uT_line(line, sizeof(line), "Z: ", z_uT);
  ssd1306_SetCursor(0, 36);
  ssd1306_WriteString(line, Font_7x10, White);

  oled_draw_xy_marker(x_uT, y_uT);

  ssd1306_UpdateScreen();
}


/* USER CODE END 0 */

/**
  * @brief  The application entry point.
  * @retval int
  */
int main(void)
{

  /* USER CODE BEGIN 1 */

  /* USER CODE END 1 */

  /* MCU Configuration--------------------------------------------------------*/

  /* Reset of all peripherals, Initializes the Flash interface and the Systick. */
  HAL_Init();

  /* USER CODE BEGIN Init */

  /* USER CODE END Init */

  /* Configure the system clock */
  SystemClock_Config();

  /* USER CODE BEGIN SysInit */

  /* USER CODE END SysInit */

  /* Initialize all configured peripherals */
  MX_GPIO_Init();
  MX_USART2_UART_Init();
  MX_USART3_UART_Init();
  MX_I2C1_Init();
  MX_SPI1_Init();
  /* USER CODE BEGIN 2 */
  char msg[192];
  char sx[16];
  char sy[16];
  char sz[16];
  char so_x[16];
  char so_y[16];
  char so_z[16];
  int16_t mx = 0;
  int16_t my = 0;
  int16_t mz = 0;
  float mx_uT = 0.0f;
  float my_uT = 0.0f;
  float mz_uT = 0.0f;
  uint8_t ina_present = 0;
  uint32_t next_sample_tick = 0;
  uint8_t mag_ready = 0;
  float input_signal[NEAI_TOTAL_INPUT_VALUES] = {0};
  float probabilities[NEAI_NUMBER_OF_CLASSES] = {0};
  int id_class = -1;
  uint16_t sample_idx = 0;
  uint8_t class_probability = 0;
  uint8_t ai_runtime_state = AI_STATE_CALIBRATING;
  uint8_t calibration_count = 0;
  float calibration_mean_x_sum = 0.0f;
  float calibration_mean_y_sum = 0.0f;
  float calibration_mean_z_sum = 0.0f;
  float runtime_baseline_x = NEAI_TRAIN_LEZY_MEAN_X_UT;
  float runtime_baseline_y = NEAI_TRAIN_LEZY_MEAN_Y_UT;
  float runtime_baseline_z = NEAI_TRAIN_LEZY_MEAN_Z_UT;
  enum neai_state init_ret = NEAI_ERROR;
  enum neai_state cls_ret = NEAI_ERROR;
  enum neai_state last_neai_error = NEAI_OK;
  const char *neai_library_id = NULL;

  i2c_scan_log();
  ssd1306_Init();
  ssd1306_Fill(Black);
  ssd1306_SetCursor(0, 0);
  ssd1306_WriteString("MAG init...", Font_7x10, White);
  ssd1306_UpdateScreen();

  ina_present = (HAL_I2C_IsDeviceReady(&hi2c1, INAAddress, 2, 10) == HAL_OK) ? 1U : 0U;
  if (ina_present == 0U)
  {
    uart_send_all("INA@0x40 not present, INA reads disabled\r\n");
  }

  init_mag();
  mag_ready = 1;
  HAL_Delay(10);

  next_sample_tick = HAL_GetTick();

  (void)readWord(0x13);

  if (ina_present)
  {
    (void)readWordINA(0x3F);
  }

  init_ret = neai_classification_init();
  neai_library_id = neai_get_id();
  last_neai_error = init_ret;
  ai_runtime_state = (init_ret == NEAI_OK) ? AI_STATE_CALIBRATING : AI_STATE_INIT_ERROR;
  snprintf(msg, sizeof(msg), "NEAI %s classification init ret: %d\r\n", NEAI_MODEL_NAME, init_ret);
  uart_send_all(msg);
  snprintf(msg, sizeof(msg), "NEAI %s library id: %s\r\n",
           NEAI_MODEL_NAME,
           (neai_library_id != NULL) ? neai_library_id : "unknown");
  uart_send_all(msg);
  if (init_ret == NEAI_OK)
  {
    snprintf(msg, sizeof(msg), "NEAI %s calibration: %u lezy_normalnie windows, baseline-shifted raw uT input\r\n",
             NEAI_MODEL_NAME,
             (unsigned int)NEAI_CALIBRATION_WINDOWS);
    uart_send_all(msg);
    fmt_uT(sx, sizeof(sx), NEAI_TRAIN_LEZY_MEAN_X_UT);
    fmt_uT(sy, sizeof(sy), NEAI_TRAIN_LEZY_MEAN_Y_UT);
    fmt_uT(sz, sizeof(sz), NEAI_TRAIN_LEZY_MEAN_Z_UT);
    snprintf(msg, sizeof(msg), "NEAI lezy train mean uT X:%s Y:%s Z:%s classes:%d\r\n",
             sx, sy, sz, NEAI_NUMBER_OF_CLASSES);
    uart_send_all(msg);
  }

  oled_draw_status(ai_runtime_state,
                   mx_uT,
                   my_uT,
                   mz_uT,
                   id_class,
                   class_probability,
                   0U,
                   calibration_count,
                   last_neai_error);

  /* USER CODE END 2 */

  /* Infinite loop */
  /* USER CODE BEGIN WHILE */
  while (1)
  {
    /* USER CODE END WHILE */

    /* USER CODE BEGIN 3 */

    uint32_t now = HAL_GetTick();

    if (now - next_sample_tick >= NEAI_SAMPLE_PERIOD_MS)
    {
      next_sample_tick = now;

      if (ina_present)
      {
        (void)readWordINA(0x07);
      }

      if (mag_ready)
      {
        if (read_mag_xyz(&mx, &my, &mz) == HAL_OK)
        {
          mx_uT = mag_lsb_to_uT(mx);
          my_uT = mag_lsb_to_uT(my);
          mz_uT = mag_lsb_to_uT(mz);

          fmt_uT(sx, sizeof(sx), mx_uT);
          fmt_uT(sy, sizeof(sy), my_uT);
          fmt_uT(sz, sizeof(sz), mz_uT);
          snprintf(msg, sizeof(msg), "X: %s uT, Y: %s uT, Z: %s uT\r\n", sx, sy, sz);
          uart_send_all(msg);

          if (init_ret == NEAI_OK)
          {
            input_signal[sample_idx++] = mx_uT;
            input_signal[sample_idx++] = my_uT;
            input_signal[sample_idx++] = mz_uT;

            if (sample_idx >= NEAI_TOTAL_INPUT_VALUES)
            {
              float window_mean_x;
              float window_mean_y;
              float window_mean_z;
              float offset_x;
              float offset_y;
              float offset_z;

              sample_idx = 0;
              compute_neai_window_mean(input_signal, &window_mean_x, &window_mean_y, &window_mean_z);

              if (calibration_count < NEAI_CALIBRATION_WINDOWS)
              {
                calibration_mean_x_sum += window_mean_x;
                calibration_mean_y_sum += window_mean_y;
                calibration_mean_z_sum += window_mean_z;
                calibration_count++;
                ai_runtime_state = AI_STATE_CALIBRATING;

                fmt_uT(sx, sizeof(sx), window_mean_x);
                fmt_uT(sy, sizeof(sy), window_mean_y);
                fmt_uT(sz, sizeof(sz), window_mean_z);
                snprintf(msg, sizeof(msg), "NEAI %s calibration %u/%u mean X:%s Y:%s Z:%s\r\n",
                         NEAI_MODEL_NAME,
                         (unsigned int)calibration_count,
                         (unsigned int)NEAI_CALIBRATION_WINDOWS,
                         sx, sy, sz);
                uart_send_all(msg);

                if (calibration_count >= NEAI_CALIBRATION_WINDOWS)
                {
                  runtime_baseline_x = calibration_mean_x_sum / (float)calibration_count;
                  runtime_baseline_y = calibration_mean_y_sum / (float)calibration_count;
                  runtime_baseline_z = calibration_mean_z_sum / (float)calibration_count;
                  offset_x = NEAI_TRAIN_LEZY_MEAN_X_UT - runtime_baseline_x;
                  offset_y = NEAI_TRAIN_LEZY_MEAN_Y_UT - runtime_baseline_y;
                  offset_z = NEAI_TRAIN_LEZY_MEAN_Z_UT - runtime_baseline_z;
                  ai_runtime_state = AI_STATE_COLLECTING;

                  fmt_uT(sx, sizeof(sx), runtime_baseline_x);
                  fmt_uT(sy, sizeof(sy), runtime_baseline_y);
                  fmt_uT(sz, sizeof(sz), runtime_baseline_z);
                  snprintf(msg, sizeof(msg), "NEAI %s baseline uT X:%s Y:%s Z:%s\r\n",
                           NEAI_MODEL_NAME, sx, sy, sz);
                  uart_send_all(msg);
                  fmt_uT(so_x, sizeof(so_x), offset_x);
                  fmt_uT(so_y, sizeof(so_y), offset_y);
                  fmt_uT(so_z, sizeof(so_z), offset_z);
                  snprintf(msg, sizeof(msg), "NEAI %s offset uT X:%s Y:%s Z:%s\r\n",
                           NEAI_MODEL_NAME, so_x, so_y, so_z);
                  uart_send_all(msg);
                }
              }
              else
              {
                uint8_t p0;
                uint8_t p1;
                uint8_t p2;

                offset_x = NEAI_TRAIN_LEZY_MEAN_X_UT - runtime_baseline_x;
                offset_y = NEAI_TRAIN_LEZY_MEAN_Y_UT - runtime_baseline_y;
                offset_z = NEAI_TRAIN_LEZY_MEAN_Z_UT - runtime_baseline_z;
                apply_neai_baseline_offset(input_signal, offset_x, offset_y, offset_z);

                cls_ret = neai_classification(input_signal, probabilities, &id_class);
                last_neai_error = cls_ret;

                if (cls_ret == NEAI_OK)
                {
                  p0 = probability_to_percent(probabilities[NEAI_CLASS_STOI_ID]);
                  p1 = probability_to_percent(probabilities[NEAI_CLASS_ODWROCONA_ID]);
                  p2 = probability_to_percent(probabilities[NEAI_CLASS_LEZY_ID]);
                  class_probability = ((id_class >= 0) && (id_class < NEAI_NUMBER_OF_CLASSES)) ? probability_to_percent(probabilities[id_class]) : 0U;
                  ai_runtime_state = AI_STATE_READY;

                  snprintf(msg, sizeof(msg), "NEAI %s class:%d %s P0:%u P1:%u P2:%u\r\n",
                           NEAI_MODEL_NAME,
                           id_class,
                           neai_class_label(id_class),
                           (unsigned int)p0,
                           (unsigned int)p1,
                           (unsigned int)p2);
                  uart_send_all(msg);
                  fmt_uT(sx, sizeof(sx), runtime_baseline_x);
                  fmt_uT(sy, sizeof(sy), runtime_baseline_y);
                  fmt_uT(sz, sizeof(sz), runtime_baseline_z);
                  fmt_uT(so_x, sizeof(so_x), offset_x);
                  fmt_uT(so_y, sizeof(so_y), offset_y);
                  fmt_uT(so_z, sizeof(so_z), offset_z);
                  snprintf(msg, sizeof(msg), "NEAI %s baseline X:%s Y:%s Z:%s off X:%s Y:%s Z:%s\r\n",
                           NEAI_MODEL_NAME, sx, sy, sz, so_x, so_y, so_z);
                  uart_send_all(msg);
                }
                else
                {
                  class_probability = 0U;
                  id_class = -1;
                  ai_runtime_state = AI_STATE_CLASSIFY_ERROR;
                  snprintf(msg, sizeof(msg), "NEAI %s classification ret: %d\r\n", NEAI_MODEL_NAME, cls_ret);
                  uart_send_all(msg);
                }
              }
            }
          }

          oled_draw_status(ai_runtime_state,
                           mx_uT,
                           my_uT,
                           mz_uT,
                           id_class,
                           class_probability,
                           (uint16_t)(sample_idx / NEAI_INPUT_AXIS_NUMBER),
                           calibration_count,
                           last_neai_error);
        }
        else
        {
          uint32_t i2c_err = HAL_I2C_GetError(&hi2c1);
          snprintf(msg, sizeof(msg), "MAG read err! I2CERR:0x%08lX\r\n", (unsigned long)i2c_err);
          uart_send_all(msg);

          if ((i2c_err & (HAL_I2C_ERROR_TIMEOUT | HAL_I2C_ERROR_BERR | HAL_I2C_ERROR_ARLO | HAL_I2C_ERROR_AF)) != 0U)
          {
            i2c1_recover();

            if (HAL_I2C_IsDeviceReady(&hi2c1, 0x3C, 2, 20) == HAL_OK)
            {
              init_mag();
            }
          }
        }
      }
    }
  }
  /* USER CODE END 3 */
}

/**
  * @brief System Clock Configuration
  * @retval None
  */
void SystemClock_Config(void)
{
  RCC_OscInitTypeDef RCC_OscInitStruct = {0};
  RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};

  /** Configure the main internal regulator output voltage
  */
  if (HAL_PWREx_ControlVoltageScaling(PWR_REGULATOR_VOLTAGE_SCALE1) != HAL_OK)
  {
    Error_Handler();
  }

  /** Initializes the RCC Oscillators according to the specified parameters
  * in the RCC_OscInitTypeDef structure.
  */
  RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSI;
  RCC_OscInitStruct.HSIState = RCC_HSI_ON;
  RCC_OscInitStruct.HSICalibrationValue = RCC_HSICALIBRATION_DEFAULT;
  RCC_OscInitStruct.PLL.PLLState = RCC_PLL_ON;
  RCC_OscInitStruct.PLL.PLLSource = RCC_PLLSOURCE_HSI;
  RCC_OscInitStruct.PLL.PLLM = 1;
  RCC_OscInitStruct.PLL.PLLN = 10;
  RCC_OscInitStruct.PLL.PLLP = RCC_PLLP_DIV7;
  RCC_OscInitStruct.PLL.PLLQ = RCC_PLLQ_DIV2;
  RCC_OscInitStruct.PLL.PLLR = RCC_PLLR_DIV2;
  if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK)
  {
    Error_Handler();
  }

  /** Initializes the CPU, AHB and APB buses clocks
  */
  RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK|RCC_CLOCKTYPE_SYSCLK
                              |RCC_CLOCKTYPE_PCLK1|RCC_CLOCKTYPE_PCLK2;
  RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
  RCC_ClkInitStruct.AHBCLKDivider = RCC_SYSCLK_DIV1;
  RCC_ClkInitStruct.APB1CLKDivider = RCC_HCLK_DIV1;
  RCC_ClkInitStruct.APB2CLKDivider = RCC_HCLK_DIV1;

  if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_4) != HAL_OK)
  {
    Error_Handler();
  }
}

/**
  * @brief I2C1 Initialization Function
  * @param None
  * @retval None
  */
static void MX_I2C1_Init(void)
{

  /* USER CODE BEGIN I2C1_Init 0 */
  /* USER CODE END I2C1_Init 0 */

  /* USER CODE BEGIN I2C1_Init 1 */

  /* USER CODE END I2C1_Init 1 */
  hi2c1.Instance = I2C1;
  hi2c1.Init.Timing = 0x10909CEC;
  hi2c1.Init.OwnAddress1 = 0;
  hi2c1.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
  hi2c1.Init.DualAddressMode = I2C_DUALADDRESS_DISABLE;
  hi2c1.Init.OwnAddress2 = 0;
  hi2c1.Init.OwnAddress2Masks = I2C_OA2_NOMASK;
  hi2c1.Init.GeneralCallMode = I2C_GENERALCALL_DISABLE;
  hi2c1.Init.NoStretchMode = I2C_NOSTRETCH_DISABLE;
  if (HAL_I2C_Init(&hi2c1) != HAL_OK)
  {
    Error_Handler();
  }

  /** Configure Analogue filter
  */
  if (HAL_I2CEx_ConfigAnalogFilter(&hi2c1, I2C_ANALOGFILTER_ENABLE) != HAL_OK)
  {
    Error_Handler();
  }

  /** Configure Digital filter
  */
  if (HAL_I2CEx_ConfigDigitalFilter(&hi2c1, 0) != HAL_OK)
  {
    Error_Handler();
  }
  /* USER CODE BEGIN I2C1_Init 2 */

  /* USER CODE END I2C1_Init 2 */

}

/**
  * @brief SPI1 Initialization Function
  * @param None
  * @retval None
  */
static void MX_SPI1_Init(void)
{

  /* USER CODE BEGIN SPI1_Init 0 */


  /* USER CODE END SPI1_Init 0 */

  /* USER CODE BEGIN SPI1_Init 1 */



  /* USER CODE END SPI1_Init 1 */
  /* SPI1 parameter configuration*/
  hspi1.Instance = SPI1;
  hspi1.Init.Mode = SPI_MODE_MASTER;
  hspi1.Init.Direction = SPI_DIRECTION_2LINES;
  hspi1.Init.DataSize = SPI_DATASIZE_8BIT;
  hspi1.Init.CLKPolarity = SPI_POLARITY_LOW;
  hspi1.Init.CLKPhase = SPI_PHASE_1EDGE;
  hspi1.Init.NSS = SPI_NSS_SOFT;
  hspi1.Init.BaudRatePrescaler = SPI_BAUDRATEPRESCALER_8;
  hspi1.Init.FirstBit = SPI_FIRSTBIT_MSB;
  hspi1.Init.TIMode = SPI_TIMODE_DISABLE;
  hspi1.Init.CRCCalculation = SPI_CRCCALCULATION_DISABLE;
  hspi1.Init.CRCPolynomial = 7;
  hspi1.Init.CRCLength = SPI_CRC_LENGTH_DATASIZE;
  hspi1.Init.NSSPMode = SPI_NSS_PULSE_ENABLE;
  if (HAL_SPI_Init(&hspi1) != HAL_OK)
  {
    Error_Handler();
  }
  /* USER CODE BEGIN SPI1_Init 2 */

  /* USER CODE END SPI1_Init 2 */

}

/**
  * @brief USART2 Initialization Function
  * @param None
  * @retval None
  */
static void MX_USART2_UART_Init(void)
{

  /* USER CODE BEGIN USART2_Init 0 */

  /* USER CODE END USART2_Init 0 */

  /* USER CODE BEGIN USART2_Init 1 */

  /* USER CODE END USART2_Init 1 */
  huart2.Instance = USART2;
  huart2.Init.BaudRate = 115200;
  huart2.Init.WordLength = UART_WORDLENGTH_8B;
  huart2.Init.StopBits = UART_STOPBITS_1;
  huart2.Init.Parity = UART_PARITY_NONE;
  huart2.Init.Mode = UART_MODE_TX_RX;
  huart2.Init.HwFlowCtl = UART_HWCONTROL_NONE;
  huart2.Init.OverSampling = UART_OVERSAMPLING_16;
  huart2.Init.OneBitSampling = UART_ONE_BIT_SAMPLE_DISABLE;
  huart2.AdvancedInit.AdvFeatureInit = UART_ADVFEATURE_NO_INIT;
  if (HAL_UART_Init(&huart2) != HAL_OK)
  {
    Error_Handler();
  }
  /* USER CODE BEGIN USART2_Init 2 */

  /* USER CODE END USART2_Init 2 */

}

/**
  * @brief USART3 Initialization Function
  * @param None
  * @retval None
  */
static void MX_USART3_UART_Init(void)
{

  /* USER CODE BEGIN USART3_Init 0 */

  /* USER CODE END USART3_Init 0 */

  /* USER CODE BEGIN USART3_Init 1 */

  /* USER CODE END USART3_Init 1 */
  huart3.Instance = USART3;
  huart3.Init.BaudRate = 115200;
  huart3.Init.WordLength = UART_WORDLENGTH_8B;
  huart3.Init.StopBits = UART_STOPBITS_1;
  huart3.Init.Parity = UART_PARITY_NONE;
  huart3.Init.Mode = UART_MODE_TX_RX;
  huart3.Init.HwFlowCtl = UART_HWCONTROL_NONE;
  huart3.Init.OverSampling = UART_OVERSAMPLING_16;
  huart3.Init.OneBitSampling = UART_ONE_BIT_SAMPLE_DISABLE;
  huart3.AdvancedInit.AdvFeatureInit = UART_ADVFEATURE_NO_INIT;
  if (HAL_UART_Init(&huart3) != HAL_OK)
  {
    Error_Handler();
  }
  /* USER CODE BEGIN USART3_Init 2 */

  /* USER CODE END USART3_Init 2 */

}

/**
  * @brief GPIO Initialization Function
  * @param None
  * @retval None
  */
static void MX_GPIO_Init(void)
{
  GPIO_InitTypeDef GPIO_InitStruct = {0};
  /* USER CODE BEGIN MX_GPIO_Init_1 */
  /* USER CODE END MX_GPIO_Init_1 */

  /* GPIO Ports Clock Enable */
  __HAL_RCC_GPIOC_CLK_ENABLE();
  __HAL_RCC_GPIOH_CLK_ENABLE();
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();

  /*Configure GPIO pin Output Level */
  HAL_GPIO_WritePin(GPIOC, GPIO_PIN_7, GPIO_PIN_RESET);

  /*Configure GPIO pin Output Level */
  HAL_GPIO_WritePin(GPIOA, GPIO_PIN_9, GPIO_PIN_RESET);

  /*Configure GPIO pin Output Level */
  HAL_GPIO_WritePin(GPIOB, GPIO_PIN_6, GPIO_PIN_RESET);

  /*Configure GPIO pin : B1_Pin */
  GPIO_InitStruct.Pin = B1_Pin;
  GPIO_InitStruct.Mode = GPIO_MODE_IT_FALLING;
  GPIO_InitStruct.Pull = GPIO_NOPULL;
  HAL_GPIO_Init(B1_GPIO_Port, &GPIO_InitStruct);

  /*Configure GPIO pin : PC7 */
  GPIO_InitStruct.Pin = GPIO_PIN_7;
  GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP;
  GPIO_InitStruct.Pull = GPIO_NOPULL;
  GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(GPIOC, &GPIO_InitStruct);

  /*Configure GPIO pin : PA9 */
  GPIO_InitStruct.Pin = GPIO_PIN_9;
  GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP;
  GPIO_InitStruct.Pull = GPIO_NOPULL;
  GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(GPIOA, &GPIO_InitStruct);

  /*Configure GPIO pin : PB6 */
  GPIO_InitStruct.Pin = GPIO_PIN_6;
  GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP;
  GPIO_InitStruct.Pull = GPIO_NOPULL;
  GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(GPIOB, &GPIO_InitStruct);

  /* USER CODE BEGIN MX_GPIO_Init_2 */
  /* USER CODE END MX_GPIO_Init_2 */
}

/* USER CODE BEGIN 4 */

/* USER CODE END 4 */

/**
  * @brief  This function is executed in case of error occurrence.
  * @retval None
  */
void Error_Handler(void)
{
  /* USER CODE BEGIN Error_Handler_Debug */
  /* User can add his own implementation to report the HAL error return state */
  __disable_irq();
  while (1)
  {
  }
  /* USER CODE END Error_Handler_Debug */
}
#ifdef USE_FULL_ASSERT
/**
  * @brief  Reports the name of the source file and the source line number
  *         where the assert_param error has occurred.
  * @param  file: pointer to the source file name
  * @param  line: assert_param error line source number
  * @retval None
  */
void assert_failed(uint8_t *file, uint32_t line)
{
  /* USER CODE BEGIN 6 */
  /* User can add his own implementation to report the file name and line number,
     ex: printf("Wrong parameters value: file %s on line %d\r\n", file, line) */
  /* USER CODE END 6 */
}
#endif /* USE_FULL_ASSERT */
