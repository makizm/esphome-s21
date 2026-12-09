// Daikin S21 climate for ESPHome.
// Ported from ESP32-Faikout (https://codeberg.org/RevK/ESP32-Faikout, ESP/main/Faikout.c),
// copyright (c) 2022 Adrian Kennard, Andrews & Arnold Ltd. GPL 3.0: see LICENSE.
#include "daikin_s21.h"

#include <cmath>

#include "esphome/core/hal.h"
#include "esphome/core/helpers.h"
#include "esphome/core/log.h"

namespace esphome {
namespace daikin_s21 {

static const char *const TAG = "daikin_s21";

static const uint8_t STX = 2;
static const uint8_t ETX = 3;
static const uint8_t ACK = 6;
static const uint8_t NAK = 21;

static const uint32_t RX_TIMEOUT_MS = 600;  // Faikout READ_TIMEOUT (500ms) plus our own transmit time at 2400 Baud
static const uint32_t TX_GAP_MS = 30;       // quiet time between exchanges
static const uint8_t MAX_FAILS = 8;         // then a poll is treated as unsupported by this model
static const uint8_t MAX_DEAD_CYCLES = 3;   // poll cycles with no reply before reporting offline

// S21 mode characters (G1/D1 byte 1)
static const char AC_MODE_AUTO = '0';
static const char AC_MODE_DRY = '2';
static const char AC_MODE_COOL = '3';
static const char AC_MODE_HEAT = '4';
static const char AC_MODE_FAN = '6';

// S21 fan characters (G1/D1 byte 3)
static const char AC_FAN_AUTO = 'A';
static const char AC_FAN_QUIET = 'B';
static const char AC_FAN_1 = '3';
static const char AC_FAN_3 = '5';
static const char AC_FAN_5 = '7';

// Set point is one character, '@' is 18C, 0.5C per step
static const char AC_MIN_TEMP_VALUE = '@';

// Sum of everything between STX and the checksum; framing bytes are never used as a checksum
static uint8_t s21_checksum(const uint8_t *buf, uint8_t len) {
  uint8_t c = 0;
  for (uint8_t i = 1; i < len - 2; i++)
    c += buf[i];
  if (c == STX || c == ETX || c == ACK || c == NAK)
    c += 2;
  return c;
}

static bool mode_has_setpoint(char ac_mode) {
  return ac_mode != AC_MODE_DRY && ac_mode != AC_MODE_FAN;
}

static climate::ClimateMode decode_mode(char ac_mode) {
  switch (ac_mode) {
    case AC_MODE_DRY:
      return climate::CLIMATE_MODE_DRY;
    case AC_MODE_COOL:
      return climate::CLIMATE_MODE_COOL;
    case AC_MODE_HEAT:
      return climate::CLIMATE_MODE_HEAT;
    case AC_MODE_FAN:
      return climate::CLIMATE_MODE_FAN_ONLY;
    default:  // '0', '1' and '7' are all seen for auto
      return climate::CLIMATE_MODE_HEAT_COOL;
  }
}

static char encode_mode(climate::ClimateMode mode) {
  switch (mode) {
    case climate::CLIMATE_MODE_DRY:
      return AC_MODE_DRY;
    case climate::CLIMATE_MODE_COOL:
      return AC_MODE_COOL;
    case climate::CLIMATE_MODE_HEAT:
      return AC_MODE_HEAT;
    case climate::CLIMATE_MODE_FAN_ONLY:
      return AC_MODE_FAN;
    default:
      return AC_MODE_AUTO;
  }
}

// The unit has five speeds; Home Assistant gets low/medium/high (speeds 1/3/5)
static climate::ClimateFanMode decode_fan(char ac_fan) {
  switch (ac_fan) {
    case AC_FAN_QUIET:
      return climate::CLIMATE_FAN_QUIET;
    case '3':
      return climate::CLIMATE_FAN_LOW;
    case '4':
    case '5':
      return climate::CLIMATE_FAN_MEDIUM;
    case '6':
    case '7':
      return climate::CLIMATE_FAN_HIGH;
    default:
      return climate::CLIMATE_FAN_AUTO;
  }
}

static char encode_fan(climate::ClimateFanMode fan) {
  switch (fan) {
    case climate::CLIMATE_FAN_QUIET:
      return AC_FAN_QUIET;
    case climate::CLIMATE_FAN_LOW:
      return AC_FAN_1;
    case climate::CLIMATE_FAN_MEDIUM:
      return AC_FAN_3;
    case climate::CLIMATE_FAN_HIGH:
      return AC_FAN_5;
    default:
      return AC_FAN_AUTO;
  }
}

// Sensor values are three reversed decimal digits and a sign, in 0.1C: "581+" is 18.5C
static float decode_sensor_temp(const uint8_t *p) {
  for (uint8_t i = 0; i < 3; i++) {
    if (p[i] < '0' || p[i] > '9')
      return NAN;
  }
  int v = (p[0] - '0') + (p[1] - '0') * 10 + (p[2] - '0') * 100;
  if (p[3] == '-')
    v = -v;
  return v * 0.1f;
}

void DaikinS21Climate::setup() {
  this->fan_mode = climate::CLIMATE_FAN_AUTO;
  this->last_io_ = millis();
}

void DaikinS21Climate::dump_config() {
  LOG_CLIMATE("", "Daikin S21 Climate", this);
  LOG_SENSOR("  ", "Outdoor Temperature", this->outdoor_sensor_);
  LOG_UPDATE_INTERVAL(this);
  ESP_LOGCONFIG(TAG, "  Unit is %s", this->online_ ? "responding" : "NOT responding");
  for (const auto &poll : this->polls_) {
    if (poll.unsupported)
      ESP_LOGCONFIG(TAG, "  %c%c not supported by this unit", poll.cmd, poll.cmd2);
  }
}

climate::ClimateTraits DaikinS21Climate::traits() {
  auto traits = climate::ClimateTraits();
  traits.add_feature_flags(climate::CLIMATE_SUPPORTS_CURRENT_TEMPERATURE);
  traits.set_supported_modes({
      climate::CLIMATE_MODE_OFF,
      climate::CLIMATE_MODE_HEAT_COOL,
      climate::CLIMATE_MODE_COOL,
      climate::CLIMATE_MODE_HEAT,
      climate::CLIMATE_MODE_DRY,
      climate::CLIMATE_MODE_FAN_ONLY,
  });
  traits.set_supported_fan_modes({
      climate::CLIMATE_FAN_AUTO,
      climate::CLIMATE_FAN_QUIET,
      climate::CLIMATE_FAN_LOW,
      climate::CLIMATE_FAN_MEDIUM,
      climate::CLIMATE_FAN_HIGH,
  });
  traits.set_supported_swing_modes({
      climate::CLIMATE_SWING_OFF,
      climate::CLIMATE_SWING_VERTICAL,
      climate::CLIMATE_SWING_HORIZONTAL,
      climate::CLIMATE_SWING_BOTH,
  });
  traits.set_visual_min_temperature(10);
  traits.set_visual_max_temperature(32);
  traits.set_visual_target_temperature_step(0.5f);  // S21 only does 0.5C steps
  traits.set_visual_current_temperature_step(0.1f);
  return traits;
}

void DaikinS21Climate::control(const climate::ClimateCall &call) {
  if (call.get_mode().has_value()) {
    this->mode = *call.get_mode();
    this->pending_d1_ = true;
  }
  if (call.get_target_temperature().has_value()) {
    this->target_temperature = std::round(*call.get_target_temperature() * 2.0f) / 2.0f;
    this->pending_d1_ = true;
  }
  if (call.get_fan_mode().has_value()) {
    this->set_fan_mode_(*call.get_fan_mode());
    this->pending_d1_ = true;
  }
  if (call.get_swing_mode().has_value()) {
    this->swing_mode = *call.get_swing_mode();
    this->pending_d5_ = true;
  }
  // Optimistic; the next F1/F5 poll shows what the unit actually accepted
  this->publish_state();
}

void DaikinS21Climate::update() {
  if (this->cycle_active_)
    return;  // previous cycle still running (unit slow or absent)
  this->cycle_active_ = true;
  this->cycle_ok_ = false;
  this->poll_pos_ = 0;
}

void DaikinS21Climate::loop() {
  while (this->available()) {
    uint8_t c;
    if (!this->read_byte(&c))
      break;
    this->last_io_ = millis();
    switch (this->state_) {
      case State::IDLE:
        break;  // nothing expected, drop it
      case State::WAIT_ACK:
        if (c == ACK) {
          if (this->tx_cmd_ == 'D') {
            this->finish_(true);  // settings get an ACK only
          } else {
            this->state_ = State::WAIT_STX;
          }
        } else if (c == NAK) {
          this->finish_(false, true);
        } else if (c == STX) {  // some models skip the ACK
          this->rx_[0] = c;
          this->rx_len_ = 1;
          this->state_ = State::WAIT_ETX;
        }
        break;
      case State::WAIT_STX:
        if (c == STX) {
          this->rx_[0] = c;
          this->rx_len_ = 1;
          this->state_ = State::WAIT_ETX;
        }
        break;
      case State::WAIT_ETX:
        if (this->rx_len_ >= sizeof(this->rx_)) {
          ESP_LOGW(TAG, "%c%c: response too long", this->tx_cmd_, this->tx_cmd2_);
          this->finish_(false);
          break;
        }
        this->rx_[this->rx_len_++] = c;
        if (c == ETX) {
          // ACK regardless of quality, otherwise the unit sends it again
          this->write_byte(ACK);
          this->handle_packet_();
        }
        break;
    }
  }

  uint32_t idle = millis() - this->last_io_;
  if (this->state_ != State::IDLE) {
    if (idle > RX_TIMEOUT_MS) {
      ESP_LOGV(TAG, "%c%c: timeout", this->tx_cmd_, this->tx_cmd2_);
      this->finish_(false);
    }
  } else if (idle >= TX_GAP_MS) {
    this->start_next_();
  }
}

void DaikinS21Climate::start_next_() {
  // User changes go out before any further polling
  if (this->pending_d1_) {
    this->send_d1_();
    return;
  }
  if (this->pending_d5_) {
    this->send_d5_();
    return;
  }
  if (this->repoll_) {  // confirm what the unit made of the change
    this->repoll_ = false;
    this->cycle_active_ = true;
    this->poll_pos_ = 0;
  }
  if (!this->cycle_active_)
    return;

  while (this->poll_pos_ < POLL_COUNT) {
    uint8_t i = this->poll_pos_++;
    if (this->polls_[i].unsupported)
      continue;
    // F9 (coarse 0.5C temperatures) is only a fallback for units without RH/Ra
    if (i == POLL_F9 && !this->polls_[POLL_RH].unsupported && !this->polls_[POLL_RA].unsupported)
      continue;
    this->send_(this->polls_[i].cmd, this->polls_[i].cmd2, nullptr, 0, i);
    return;
  }

  // End of cycle
  this->cycle_active_ = false;
  if (this->cycle_ok_) {
    this->dead_cycles_ = 0;
    this->set_online_(true);
  } else if (this->dead_cycles_ < MAX_DEAD_CYCLES && ++this->dead_cycles_ == MAX_DEAD_CYCLES) {
    this->set_online_(false);
  }
  if (this->changed_ && this->online_) {
    this->changed_ = false;
    this->publish_state();
  }
}

void DaikinS21Climate::send_(char cmd, char cmd2, const char *payload, uint8_t payload_len, int8_t poll) {
  uint8_t buf[16];
  uint8_t len = 0;
  buf[len++] = STX;
  buf[len++] = cmd;
  buf[len++] = cmd2;
  for (uint8_t i = 0; i < payload_len; i++)
    buf[len++] = payload[i];
  len += 2;
  buf[len - 2] = s21_checksum(buf, len);
  buf[len - 1] = ETX;

  // Anything still in the receive buffer is stale
  uint8_t junk;
  while (this->available())
    this->read_byte(&junk);

  this->write_array(buf, len);
  this->tx_cmd_ = cmd;
  this->tx_cmd2_ = cmd2;
  this->tx_poll_ = poll;
  this->rx_len_ = 0;
  this->state_ = State::WAIT_ACK;
  this->last_io_ = millis();
}

void DaikinS21Climate::send_d1_() {
  this->pending_d1_ = false;
  this->repoll_ = true;
  bool power = this->mode != climate::CLIMATE_MODE_OFF;
  if (power)
    this->ac_mode_ = encode_mode(this->mode);
  char p[4];
  p[0] = power ? '1' : '0';
  p[1] = this->ac_mode_;
  if (mode_has_setpoint(this->ac_mode_) && !std::isnan(this->target_temperature)) {
    p[2] = AC_MIN_TEMP_VALUE + (int) lroundf((this->target_temperature - 18.0f) * 2.0f);
  } else {
    p[2] = AC_MIN_TEMP_VALUE;  // no set point in dry/fan modes
  }
  p[3] = encode_fan(this->fan_mode.value_or(climate::CLIMATE_FAN_AUTO));
  ESP_LOGD(TAG, "Sending D1 %.4s", p);
  this->send_('D', '1', p, sizeof(p), NO_POLL);
}

void DaikinS21Climate::send_d5_() {
  this->pending_d5_ = false;
  this->repoll_ = true;
  bool v = this->swing_mode == climate::CLIMATE_SWING_VERTICAL || this->swing_mode == climate::CLIMATE_SWING_BOTH;
  bool h = this->swing_mode == climate::CLIMATE_SWING_HORIZONTAL || this->swing_mode == climate::CLIMATE_SWING_BOTH;
  char p[4];
  p[0] = '0' + (h ? 2 : 0) + (v ? 1 : 0) + (h && v ? 4 : 0);
  p[1] = (h || v) ? '?' : '0';
  p[2] = '0';
  p[3] = '0';
  ESP_LOGD(TAG, "Sending D5 %.4s", p);
  this->send_('D', '5', p, sizeof(p), NO_POLL);
}

void DaikinS21Climate::finish_(bool ok, bool nak) {
  if (this->tx_poll_ != NO_POLL) {
    Poll &poll = this->polls_[this->tx_poll_];
    if (ok) {
      poll.fails = 0;
      this->cycle_ok_ = true;
    } else if (this->tx_poll_ != POLL_F1 && (nak || this->cycle_ok_) && ++poll.fails >= MAX_FAILS) {
      // Only counted while the unit is otherwise talking, so a disconnected lead does not disable polls
      poll.unsupported = true;
      ESP_LOGW(TAG, "%c%c is not supported by this unit, no longer polling it", poll.cmd, poll.cmd2);
    }
  } else if (!ok) {
    ESP_LOGW(TAG, "%c%c setting %s", this->tx_cmd_, this->tx_cmd2_, nak ? "rejected by the unit (NAK)" : "not acknowledged");
  }
  this->state_ = State::IDLE;
  this->tx_poll_ = NO_POLL;
  this->last_io_ = millis();
}

void DaikinS21Climate::handle_packet_() {
  const uint8_t len = this->rx_len_;
  if (len < 5 || s21_checksum(this->rx_, len) != this->rx_[len - 2]) {
    char hex[format_hex_pretty_size(sizeof(this->rx_))];
    ESP_LOGW(TAG, "%c%c: bad response %s", this->tx_cmd_, this->tx_cmd2_,
             format_hex_pretty_to(hex, this->rx_, len));
    this->finish_(false);
    return;
  }
  // The reply to a poll is its first letter plus one (F1 -> G1, RH -> SH)
  if (this->rx_[1] != this->tx_cmd_ + 1 || this->rx_[2] != this->tx_cmd2_) {
    ESP_LOGD(TAG, "%c%c: unexpected %c%c, still waiting", this->tx_cmd_, this->tx_cmd2_, this->rx_[1], this->rx_[2]);
    this->state_ = State::WAIT_STX;
    return;
  }
  this->handle_response_(this->rx_[1], this->rx_[2], this->rx_ + 3, len - 5);
  this->finish_(true);
}

void DaikinS21Climate::handle_response_(char cmd, char cmd2, const uint8_t *p, uint8_t len) {
  ESP_LOGV(TAG, "%c%c %.*s", cmd, cmd2, len, (const char *) p);
  auto set_current = [this](float t) {
    if (std::isnan(t) || t >= 100)  // sanity check, as Faikout
      return;
    if (this->current_temperature != t) {
      this->current_temperature = t;
      this->changed_ = true;
    }
  };
  auto set_outdoor = [this](float t) {
    if (std::isnan(t) || t >= 100 || this->outdoor_sensor_ == nullptr)
      return;
    if (!this->outdoor_sensor_->has_state() || this->outdoor_sensor_->get_raw_state() != t)
      this->outdoor_sensor_->publish_state(t);
  };

  if (cmd == 'G' && cmd2 == '1' && len >= 4) {
    if (this->pending_d1_)
      return;  // a change is queued, this is already stale
    bool power = p[0] == '1';
    this->ac_mode_ = p[1];
    climate::ClimateMode mode = power ? decode_mode(p[1]) : climate::CLIMATE_MODE_OFF;
    if (this->mode != mode) {
      this->mode = mode;
      this->changed_ = true;
    }
    if (mode_has_setpoint(p[1])) {
      float target = 18.0f + 0.5f * ((int) p[2] - AC_MIN_TEMP_VALUE);
      if (this->target_temperature != target) {
        this->target_temperature = target;
        this->changed_ = true;
      }
    }
    if (this->set_fan_mode_(decode_fan(p[3])))
      this->changed_ = true;
  } else if (cmd == 'G' && cmd2 == '5' && len >= 1) {
    if (this->pending_d5_)
      return;
    bool v = p[0] & 1;
    bool h = p[0] & 2;
    climate::ClimateSwingMode swing = v && h ? climate::CLIMATE_SWING_BOTH
                                      : v    ? climate::CLIMATE_SWING_VERTICAL
                                      : h    ? climate::CLIMATE_SWING_HORIZONTAL
                                             : climate::CLIMATE_SWING_OFF;
    if (this->swing_mode != swing) {
      this->swing_mode = swing;
      this->changed_ = true;
    }
  } else if (cmd == 'S' && cmd2 == 'H' && len >= 4) {
    set_current(decode_sensor_temp(p));
  } else if (cmd == 'S' && cmd2 == 'a' && len >= 4) {
    set_outdoor(decode_sensor_temp(p));
  } else if (cmd == 'G' && cmd2 == '9' && len >= 2) {
    if (this->polls_[POLL_RH].unsupported)
      set_current(((int) p[0] - 0x80) / 2.0f);
    if (this->polls_[POLL_RA].unsupported)
      set_outdoor(((int) p[1] - 0x80) / 2.0f);
  }
}

void DaikinS21Climate::set_online_(bool online) {
  if (online == this->online_)
    return;
  this->online_ = online;
  if (online) {
    ESP_LOGI(TAG, "Unit is responding");
    this->status_clear_warning();
    this->changed_ = true;  // publish the first full state
  } else {
    ESP_LOGW(TAG, "Unit is not responding - check wiring, power and UART inversion");
    this->status_set_warning();
  }
}

}  // namespace daikin_s21
}  // namespace esphome
