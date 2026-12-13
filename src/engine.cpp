#include "engine.hpp"
namespace tradert {
Result Engine::process(const Order& o) {
    auto reject=[&](Reason r){return Result{r,0,position_};};
    if(o.id<=0 || o.ts_ms<0 || (o.side!=1 && o.side!=-1) || o.qty<=0 || o.qty>max_quantity || o.bid<=0 || o.ask<o.bid || o.ask>max_price) return reject(Reason::Invalid);
    if(o.ask-o.bid>limits_.max_spread) return reject(Reason::Spread);
    if(o.qty>limits_.max_order) return reject(Reason::Quantity);
    auto price=o.side==1?o.ask:o.bid;
    if(o.qty*price>limits_.max_notional) return reject(Reason::Notional);
    auto next=position_+o.side*o.qty;
    if(next>limits_.max_position || next < -limits_.max_position) return reject(Reason::Position);
    position_=next; return {Reason::Filled,price,position_};
}
const char* reason_name(Reason r){switch(r){case Reason::Filled:return "FILLED";case Reason::Invalid:return "INVALID";case Reason::Spread:return "SPREAD";case Reason::Quantity:return "QUANTITY";case Reason::Notional:return "NOTIONAL";case Reason::Position:return "POSITION";}return "UNKNOWN";}
}
