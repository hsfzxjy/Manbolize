#pragma once
#include <memory>
class Speech;
class Service {
    struct Impl;
    std::unique_ptr<Impl> impl;

   public:
    explicit Service(Speech& speech);
    ~Service();
    bool start(int port);
    void stop();
};
