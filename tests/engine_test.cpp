#include "transport.hpp"
#include <iostream>
#include <stdexcept>
using namespace tradert;
void check(bool b){if(!b)throw std::runtime_error("Assertion failed");}
void suite(bool native){auto e=make_transport(native);Order o{1,1,10000,10002,5,1};
for(int i=0;i<4;++i){auto r=e->submit(o);check(r.reason==Reason::Filled&&r.fill_price==10002&&r.position==(i+1)*5);}
check(e->submit(o).reason==Reason::Position);o.qty=50;check(e->submit(o).reason==Reason::Quantity);o.qty=5;o.ask=10020;check(e->submit(o).reason==Reason::Spread);o.ask=10002;o.side=-1;auto r=e->submit(o);check(r.reason==Reason::Filled&&r.position==15&&r.fill_price==10000);o.qty=0;check(e->submit(o).reason==Reason::Invalid);o.qty=5;o.side=1;o.bid=999999;o.ask=1000000;check(e->submit(o).reason==Reason::Notional);}
int main(){try{suite(false);if(native_available())suite(true);std::cout<<"Risk tests PASS\n";return 0;}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
