#include "transport.hpp"
#include <chrono>
#include <fstream>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
using namespace tradert;
std::int64_t integer(const std::string& s){size_t n=0; auto x=std::stoll(s,&n); if(n!=s.size()) throw std::runtime_error("Invalid integer: "+s);return x;}
std::vector<Tick> load(const std::string& path){
    std::ifstream f(path); if(!f)throw std::runtime_error("Cannot open input");
    std::string line; if(!std::getline(f,line))throw std::runtime_error("Empty input");
    if(!line.empty()&&line.back()=='\r')line.pop_back();
    if(line!="ts_ms,bid_ticks,ask_ticks")throw std::runtime_error("Invalid CSV header");
    std::vector<Tick> ticks; while(std::getline(f,line)){
        if(!line.empty()&&line.back()=='\r')line.pop_back();
        if(line.empty())continue;
        std::stringstream ss(line);std::string a,b,c;
        if(!std::getline(ss,a,',')||!std::getline(ss,b,',')||!std::getline(ss,c)||c.find(',')!=std::string::npos)throw std::runtime_error("Invalid tick row");
        Tick t{integer(a),integer(b),integer(c)};
        if(t.ts_ms<0||t.bid<=0||t.ask<t.bid||t.ask>max_price||(!ticks.empty()&&t.ts_ms<ticks.back().ts_ms))throw std::runtime_error("Invalid or unordered tick");
        if(ticks.size()>=1000000)throw std::runtime_error("Input exceeds 1 million ticks");
        ticks.push_back(t);
    } if(ticks.empty())throw std::runtime_error("No ticks");return ticks;
}
int main(int argc,char**argv){try{
    std::vector<std::string> pos;
    Limits limits{};
    bool set_order=false,set_pos=false,set_spread=false,set_notional=false;
    constexpr std::int64_t max_notional_bound=max_price*max_quantity;
    for(int i=1;i<argc;++i){
        std::string arg=argv[i];
        if(arg.rfind("--",0)==0){
            std::string key=arg,val;
            auto eq=arg.find('=');
            if(eq!=std::string::npos){key=arg.substr(0,eq);val=arg.substr(eq+1);}
            else{
                if(i+1>=argc)throw std::runtime_error("Missing value for "+key);
                val=argv[++i];
            }
            if(key=="--max-order"){
                if(set_order)throw std::runtime_error("Duplicate "+key);
                limits.max_order=integer(val);set_order=true;
            }else if(key=="--max-position"){
                if(set_pos)throw std::runtime_error("Duplicate "+key);
                limits.max_position=integer(val);set_pos=true;
            }else if(key=="--max-spread"){
                if(set_spread)throw std::runtime_error("Duplicate "+key);
                limits.max_spread=integer(val);set_spread=true;
            }else if(key=="--max-notional"){
                if(set_notional)throw std::runtime_error("Duplicate "+key);
                limits.max_notional=integer(val);set_notional=true;
            }else throw std::runtime_error("Unknown option: "+key);
        }else pos.push_back(arg);
    }
    if(pos.size()<2||pos.size()>6){std::cerr<<"Usage: tradert input.csv output.csv [direct|native] [repeat=1] [budget_us=1000] [source=synthetic|historical] [--max-order N] [--max-position N] [--max-spread N] [--max-notional N]\n";return 2;}
    if(limits.max_order<1||limits.max_order>max_quantity||limits.max_position<1||limits.max_position>max_quantity||limits.max_spread<0||limits.max_spread>max_price||limits.max_notional<1||limits.max_notional>max_notional_bound)throw std::runtime_error("Invalid risk limits");
    std::string mode=pos.size()>2?pos[2]:(native_available()?"native":"direct"); if(mode!="native"&&mode!="direct")throw std::runtime_error("Invalid mode");
    auto repeat=pos.size()>3?integer(pos[3]):1, budget=pos.size()>4?integer(pos[4]):1000; std::string source=pos.size()>5?pos[5]:"synthetic";
    if(repeat<1||repeat>10000||budget<1||budget>1000000000||(source!="synthetic"&&source!="historical"))throw std::runtime_error("Invalid repeat/budget/source");
    auto ticks=load(pos[0]);if(ticks.size()*static_cast<unsigned long long>(repeat)>2000000)throw std::runtime_error("Too many events");
    // Reserve before timing; disk I/O outside measured interval and replay loop.
    struct Event{Order o;Result r;std::int64_t ns;std::int64_t run;};std::vector<Event> events;events.reserve(ticks.size()*static_cast<size_t>(repeat));
    for(std::int64_t run=1;run<=repeat;++run){auto transport=make_transport(mode=="native",limits);
        for(size_t i=0;i<ticks.size();++i){const auto& t=ticks[i];const int pattern=i%8;
            Order o{static_cast<std::int64_t>(events.size()+1),t.ts_ms,t.bid,t.ask,pattern==4?50:5,pattern==5||pattern==6||pattern==7?-1:1};
            const auto start=std::chrono::steady_clock::now();auto r=transport->submit(o);const auto stop=std::chrono::steady_clock::now();
            auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(stop-start).count();events.push_back({o,r,ns,run});
        }
    }
    std::ofstream out(pos[1]);if(!out)throw std::runtime_error("Cannot write output");
    out<<"platform,mode,source,run,order_id,ts_ms,side,qty,bid_ticks,ask_ticks,result,fill_ticks,position,latency_ns,budget_us,deadline_miss\n";
    size_t filled=0,misses=0;for(const auto& e:events){const auto& o=e.o;const auto& r=e.r;bool miss=e.ns>budget*1000;filled+=r.reason==Reason::Filled;misses+=miss;
        out<<platform_name()<<','<<mode<<','<<source<<','<<e.run<<','<<o.id<<','<<o.ts_ms<<','<<(o.side==1?"BUY":"SELL")<<','<<o.qty<<','<<o.bid<<','<<o.ask<<','<<reason_name(r.reason)<<','<<r.fill_price<<','<<r.position<<','<<e.ns<<','<<budget<<','<<miss<<'\n';}
    out.close();if(!out)throw std::runtime_error("Output write failed");
    std::cout<<"Platform="<<platform_name()<<" mode="<<mode<<" source="<<source<<" events="<<events.size()<<" filled="<<filled<<" rejected="<<events.size()-filled<<" budget_misses="<<misses<<'\n';return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
