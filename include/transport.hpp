#pragma once
#include "engine.hpp"
#include <memory>
namespace tradert {
class Transport { public: virtual ~Transport()=default; virtual Result submit(const Order&)=0; };
std::unique_ptr<Transport> make_transport(bool native, Limits limits={});
bool native_available();
const char* platform_name();
}
