#include "service.hpp"

#include <array>
#include <httplib.h>
#include <limits>
#include <thread>

#include "build_version.h"
#include "genie/json.hpp"
#include "speech.hpp"

using genie::json::Value;
namespace {
constexpr size_t json_limit = 16 * 1024 * 1024;
void json(httplib::Response& r, int status, std::string body) {
    r.status = status;
    r.set_content(std::move(body), "application/json; charset=utf-8");
    r.set_header("Cache-Control", "no-store");
}
void error(httplib::Response& r, int status, const std::string& code, const std::string& message) {
    json(r, status,
         "{\"error\":{\"type\":\"speech_error\",\"code\":" + Value(code).dump() +
             ",\"message\":" + Value(message).dump() + "}}");
}
}  // namespace

struct Service::Impl {
    httplib::Server server;
    Speech& speech;
    int port = 0;
    std::atomic_bool stopping{};
    std::thread thread;
    explicit Impl(Speech& s) : speech(s) {
        server.set_default_headers({{"Server", "Manbolize"}});
        server.set_socket_options([](socket_t socket) {
            httplib::set_socket_opt(socket, SOL_SOCKET, SO_EXCLUSIVEADDRUSE, 1);
        });
        server.new_task_queue = []() { return new httplib::ThreadPool(4, 4, 8); };
        server.set_payload_max_length(std::numeric_limits<size_t>::max());
        server.set_read_timeout(5, 0);
        server.set_write_timeout(15, 0);
        server.set_keep_alive_max_count(2);
        server.set_pre_routing_handler([this](const auto& req, auto& res) {
            auto host = req.get_header_value("Host");
            auto suffix = ":" + std::to_string(port);
            if (req.get_header_value_count("Host") != 1 ||
                (host != "127.0.0.1" + suffix && host != "localhost" + suffix) ||
                req.get_header_value_count("Origin") > 1 ||
                (req.has_header("Origin") && req.get_header_value("Origin") != "http://" + host)) {
                error(res, 403, "forbidden", "Loopback clients only.");
                return httplib::Server::HandlerResponse::Handled;
            }
            // Only the streaming speech handler accepts a body. Other routes must never
            // fall through to the library's unbounded, in-memory body reader.
            const bool speech_post = req.method == "POST" && req.path == "/v1/audio/speech";
            if (!speech_post &&
                (req.has_header("Transfer-Encoding") ||
                 (req.has_header("Content-Length") && req.get_header_value("Content-Length") != "0"))) {
                error(res, 400, "unexpected_body", "Only the speech endpoint accepts a request body.");
                res.set_header("Connection", "close");
                return httplib::Server::HandlerResponse::Handled;
            }
            return httplib::Server::HandlerResponse::Unhandled;
        });
        server.Get("/health", [this](const auto&, auto& r) {
            bool ready = speech.ready.load();
            json(r, ready ? 200 : 503,
                 R"({"status":")" + std::string(ready ? "ready" : "unavailable") +
                     R"(","version":")" MANBOLIZE_VERSION "\"}");
        });
        server.Get("/v1/models", [](const auto&, auto& r) {
            json(r, 200, R"({"object":"list","data":[{"id":"gpt-sovits","object":"model"}]})");
        });
        server.Get("/v1/voices", [this](const auto&, auto& r) {
            if (!speech.ready) return json(r, 200, R"({"voices":[]})");
            json(r, 200,
                 "{\"voices\":[{\"id\":" + Value(speech.voice_id).dump() +
                     ",\"label\":" + Value(speech.voice_label).dump() + ",\"available\":true}]}");
        });
        server.Get("/devices", [this](const auto&, auto& r) {
            auto& d = speech.devices;
            std::lock_guard lock(d.mutex);
            json(r, 200,
                 "{\"available\":" + Value(d.inventory).dump() +
                     ",\"roberta_npu_runs\":" + std::to_string(d.npu_runs.load()) +
                     ",\"semantic_encoder_gpu_runs\":" + std::to_string(d.gpu_runs.load()) +
                     ",\"cpu_only_requests\":" + std::to_string(d.cpu_requests.load()) +
                     ",\"fallback\":" + Value(d.fallback).dump() + "}");
        });
        server.Post("/v1/audio/speech", [this](const httplib::Request& q, httplib::Response& r,
                                               const httplib::ContentReader& reader) {
            try {
                auto type = q.get_header_value("Content-Type");
                type = type.substr(0, type.find(';'));
                std::string model = "gpt-sovits", voice, text;
                double rate = 1.0;
                std::unique_ptr<ScratchFile> upload;
                TextReader input;
                if (httplib::detail::case_ignore::equal(type, "text/plain")) {
                    if (!speech.ready)
                        throw Failure(503, "not_ready", "Voice is loading or unavailable.");
                    voice = q.has_param("voice") ? q.get_param_value("voice") : speech.voice_id;
                    if (q.has_param("speed")) {
                        auto arg = q.get_param_value("speed");
                        try {
                            auto number = genie::json::parse(arg);
                            if (!number.is_number()) throw std::invalid_argument("speed");
                            rate = number.as_double();
                        } catch (const std::exception&) {
                            throw Failure(400, "invalid_speed", "Speed must be a number.");
                        }
                    }
                    upload = std::make_unique<ScratchFile>();
                    if (!reader([&](const char* data, size_t n) {
                            upload->append(data, n);
                            return !stopping.load();
                        }))
                        throw Failure(400, "incomplete_body", "Incomplete text upload.");
                    input = [&, pos = uint64_t{}](char* out, size_t capacity) mutable {
                        auto n = upload->read(pos, out, capacity);
                        pos += n;
                        return n;
                    };
                } else if (httplib::detail::case_ignore::equal(type, "application/json")) {
                    std::string encoded;
                    bool exceeded = false;
                    if (!reader([&](const char* data, size_t n) {
                            if (n > json_limit - encoded.size()) {
                                exceeded = true;
                                return false;
                            }
                            encoded.append(data, n);
                            return true;
                        })) {
                        if (exceeded)
                            throw Failure(413, "body_too_large",
                                          "For larger documents, upload UTF-8 text/plain.");
                        throw Failure(400, "incomplete_body", "Incomplete JSON upload.");
                    }
                    (void)wide(encoded);
                    Value body;
                    try {
                        body = genie::json::parse(encoded);
                    } catch (const std::exception&) {
                        throw Failure(400, "invalid_json", "Invalid JSON.");
                    }
                    auto field = [&](const char* name) {
                        auto* v = body.find(name);
                        if (!v || !v->is_string())
                            throw Failure(400, "invalid_request",
                                          std::string("Expected string field ") + name);
                        return v->as_string();
                    };
                    model = field("model");
                    voice = field("voice");
                    text = field("input");
                    if (auto* f = body.find("response_format");
                        f && (!f->is_string() || f->as_string() != "wav"))
                        throw Failure(400, "invalid_format", "Only wav is supported.");
                    if (auto* speed = body.find("speed")) {
                        if (!speed->is_number())
                            throw Failure(400, "invalid_speed", "Speed must be a number.");
                        rate = speed->as_double();
                    }
                    input = from_text(text);
                } else
                    throw Failure(415, "unsupported_media", "Use application/json or UTF-8 text/plain.");
                if (!speech.ready) throw Failure(503, "not_ready", "Voice is loading or unavailable.");
                if (model != "gpt-sovits" || voice != speech.voice_id)
                    throw Failure(404, "not_found", "Unknown voice or model.");
                auto audio = speech.synth(
                    std::move(input), [&] { return stopping.load() || q.is_connection_closed(); }, rate);
                r.set_content_provider(static_cast<size_t>(audio->size()), "audio/wav",
                                       [audio](size_t offset, size_t length, httplib::DataSink& sink) {
                                           std::array<char, 65536> block;
                                           while (length) {
                                               auto n = audio->read(offset, block.data(),
                                                                    std::min(length, block.size()));
                                               if (!n || !sink.write(block.data(), n)) return false;
                                               offset += n;
                                               length -= n;
                                           }
                                           return true;
                                       });
            } catch (const Failure& e) {
                error(r, e.status, e.code, e.what());
            } catch (const std::exception&) {
                error(r, 500, "inference_error", "The local engine failed.");
            }
        });
        server.set_error_handler([](const auto&, auto& r) {
            if (r.body.empty())
                error(r, r.status, r.status == 413 ? "body_too_large" : "http_error",
                      "Request could not be processed.");
        });
    }
};
Service::Service(Speech& s) : impl(std::make_unique<Impl>(s)) {}
Service::~Service() { stop(); }
bool Service::start(int port) {
    if (impl->thread.joinable()) return true;
    impl->port = port;
    impl->stopping = false;
    if (!impl->server.bind_to_port("127.0.0.1", port)) return false;
    impl->thread = std::thread([this] { impl->server.listen_after_bind(); });
    impl->server.wait_until_ready();
    return impl->server.is_running();
}
void Service::stop() {
    impl->stopping = true;
    impl->server.stop();
    if (impl->thread.joinable()) impl->thread.join();
}
