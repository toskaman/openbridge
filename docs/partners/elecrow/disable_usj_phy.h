#pragma once
#include "soc/soc.h"
#include "soc/usb_serial_jtag_reg.h"
#include "hal/usb_serial_jtag_ll.h"
#include "driver/gpio.h"

static __attribute__((constructor(101))) void release_usj_gpio19_20() {
  // Release USB-Serial/JTAG PHY pads and D+ pull-up on GPIO19/GPIO20 before UART1 init
  usb_serial_jtag_ll_phy_enable_pad(false);
  CLEAR_PERI_REG_MASK(USB_SERIAL_JTAG_CONF0_REG,
                      USB_SERIAL_JTAG_DP_PULLUP |
                      USB_SERIAL_JTAG_PAD_PULL_OVERRIDE |
                      USB_SERIAL_JTAG_USB_PAD_ENABLE);
  gpio_reset_pin(GPIO_NUM_19);
  gpio_reset_pin(GPIO_NUM_20);
}
