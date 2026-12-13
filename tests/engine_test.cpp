#include "transport.hpp"
#include <iostream>
#include <stdexcept>
using namespace tradert;
void check(bool b){if(!b)throw std::runtime_error("Assertion failed");}
void suite(bool native){auto e=make_transport(native);Order o{1,1,10000,10002,5,1};
for(int i=0;i<4;++i){auto r=e->submit(o);check(r.reason==Reason::Filled&&r.fill_price==10002&&r.position==(i+1)*5);}
auto r=e->submit(o);check(r.reason==Reason::Position&&r.fill_price==0&&r.position==20);
o.qty=50;r=e->submit(o);check(r.reason==Reason::Quantity&&r.fill_price==0&&r.position==20);
o.qty=5;o.ask=10020;r=e->submit(o);check(r.reason==Reason::Spread&&r.fill_price==0&&r.position==20);
o.ask=10002;o.side=-1;r=e->submit(o);check(r.reason==Reason::Filled&&r.position==15&&r.fill_price==10000);
o.qty=0;r=e->submit(o);check(r.reason==Reason::Invalid&&r.fill_price==0&&r.position==15);
o.qty=5;o.id=0;r=e->submit(o);check(r.reason==Reason::Invalid&&r.fill_price==0&&r.position==15);
o.id=1;o.side=0;r=e->submit(o);check(r.reason==Reason::Invalid&&r.fill_price==0&&r.position==15);
o.side=1;o.bid=10005;o.ask=10002;r=e->submit(o);check(r.reason==Reason::Invalid&&r.fill_price==0&&r.position==15);
o.bid=999999;o.ask=1000000;r=e->submit(o);check(r.reason==Reason::Notional&&r.fill_price==0&&r.position==15);
o.bid=10000;o.ask=10002;o.side=-1;o.qty=10;for(int i=0;i<3;++i){r=e->submit(o);check(r.reason==Reason::Filled&&r.fill_price==10000);}
check(r.position==-15);r=e->submit(o);check(r.reason==Reason::Position&&r.fill_price==0&&r.position==-15);}
int main(){try{suite(false);if(native_available())suite(true);std::cout<<"Risk tests PASS\n";return 0;}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
