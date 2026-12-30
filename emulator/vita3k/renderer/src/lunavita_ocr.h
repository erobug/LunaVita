// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <cstdint>
#include <vector>
#ifdef LUNAVITA_UNIVERSAL
#include "lunavita_subtitles.h"
#else
namespace lunavita {
bool ocr_due();
void submit_ocr(std::vector<uint32_t> pixels, unsigned width, unsigned height);
}
#endif
