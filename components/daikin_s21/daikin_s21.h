// Daikin S21 climate for ESPHome.
// Ported from ESP32-Faikout (https://codeberg.org/RevK/ESP32-Faikout, ESP/main/Faikout.c),
// copyright (c) 2022 Adrian Kennard, Andrews & Arnold Ltd. GPL 3.0: see LICENSE.
#pragma once

#include "esphome/components/climate/climate.h"
#include "esphome/components/sensor/sensor.h"
#include "esphome/components/uart/uart.h"
#include "esphome/core/component.h"

namespace esphome {
namespace daikin_s21 {

// Basic Daikin S21 climate: power, mode, set-point, fan, swing, room and outdoor temperature.
// Protocol handling is a cut-down port of ESP32-Faikout (ESP/main/Faikout.c, daikin_s21.h).
class DaikinS21Climate : public climate::Climate, public PollingComponent, public uart::UARTDevice {
 public:
  void setup() override;
  void loop() override;
  void update() override;
  void dump_config() override;
  float get_setup_priority() const override { return setup_priority::DATA; }

  void set_outdoor_temperature_sensor(sensor::Sensor *sensor) { this->outdoor_sensor_ = sensor; }

 protected:
  climate::ClimateTraits traits() override;
  void control(const climate::ClimateCall &call) override;

  // One request the unit may or may not support; given up on after repeated failures
  struct Poll {
    char cmd;
    char cmd2;
    uint8_t fails{0};
    bool unsupported{false};
  };
  enum PollIndex : uint8_t { POLL_F1, POLL_F5, POLL_RH, POLL_RA, POLL_F9, POLL_COUNT };
  enum class State : uint8_t { IDLE, WAIT_ACK, WAIT_STX, WAIT_ETX };
  static const int8_t NO_POLL = -1;

  void start_next_();
  void send_(char cmd, char cmd2, const char *payload, uint8_t payload_len, int8_t poll);
  void send_d1_();
  void send_d5_();
  void finish_(bool ok, bool nak = false);
  void handle_packet_();
  void handle_response_(char cmd, char cmd2, const uint8_t *payload, uint8_t len);
  void set_online_(bool online);

  sensor::Sensor *outdoor_sensor_{nullptr};

  Poll polls_[POLL_COUNT] = {{'F', '1'}, {'F', '5'}, {'R', 'H'}, {'R', 'a'}, {'F', '9'}};
  uint8_t poll_pos_{POLL_COUNT};  // next poll of the current cycle, POLL_COUNT when the cycle is done
  bool cycle_active_{false};
  bool cycle_ok_{false};          // something answered in the current cycle
  uint8_t dead_cycles_{0};
  bool online_{false};

  State state_{State::IDLE};
  char tx_cmd_{0};
  char tx_cmd2_{0};
  int8_t tx_poll_{NO_POLL};
  uint32_t last_io_{0};
  uint8_t rx_[64];
  uint8_t rx_len_{0};

  bool pending_d1_{false};
  bool pending_d5_{false};
  bool repoll_{false};     // re-read F1/F5 straight after a change
  char ac_mode_{'3'};      // last S21 mode character, sent unchanged while powered off
  bool changed_{false};    // state changed during this poll cycle, publish at the end
};

}  // namespace daikin_s21
}  // namespace esphome
