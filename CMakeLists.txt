cmake_minimum_required(VERSION 3.24)
project(EasyManbo LANGUAGES C CXX RC)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
option(EASYMANBO_EXPERIMENTS "Enable inference comparison overrides" OFF)
set(SDK "${CMAKE_SOURCE_DIR}/.cache/genie")
# Pinned v0.5.0 source. Exclude the optional OpenJTalk backend and the C ABI.
file(GLOB_RECURSE GENIE_SOURCES CONFIGURE_DEPENDS
    "${SDK}/src/audio/*.cpp" "${SDK}/src/engine/*.cpp" "${SDK}/src/runtime/*.cpp"
    "${SDK}/src/scheduler/*.cpp" "${SDK}/src/text/*.cpp")
list(FILTER GENIE_SOURCES EXCLUDE REGEX "/text/japanese")
find_package(Python3 REQUIRED COMPONENTS Interpreter)
list(REMOVE_ITEM GENIE_SOURCES "${SDK}/src/text/pinyin_table.cpp")
add_custom_command(OUTPUT "${CMAKE_BINARY_DIR}/pinyin_table.cpp"
    COMMAND "${Python3_EXECUTABLE}" "${CMAKE_SOURCE_DIR}/tools/build/pinyin_table.py" "${SDK}/src/text/pinyin_table.cpp" "${CMAKE_BINARY_DIR}/pinyin_table.cpp"
    DEPENDS tools/build/pinyin_table.py "${SDK}/src/text/pinyin_table.cpp" VERBATIM)
list(REMOVE_ITEM GENIE_SOURCES "${SDK}/src/engine/engine.cpp")
add_custom_command(OUTPUT "${CMAKE_BINARY_DIR}/v2_engine.cpp"
    COMMAND "${Python3_EXECUTABLE}" "${CMAKE_SOURCE_DIR}/tools/build/v2_frontend.py" "${SDK}/src/engine/engine.cpp" "${CMAKE_BINARY_DIR}/v2_engine.cpp"
    DEPENDS tools/build/v2_frontend.py "${SDK}/src/engine/engine.cpp" VERBATIM)
list(REMOVE_ITEM GENIE_SOURCES "${SDK}/src/engine/t2s.cpp")
add_custom_command(OUTPUT "${CMAKE_BINARY_DIR}/v2_decode.cpp"
    COMMAND "${Python3_EXECUTABLE}" "${CMAKE_SOURCE_DIR}/tools/build/v2_decode.py" "${SDK}/src/engine/t2s.cpp" "${CMAKE_BINARY_DIR}/v2_decode.cpp"
    DEPENDS tools/build/v2_decode.py "${SDK}/src/engine/t2s.cpp" VERBATIM)
list(REMOVE_ITEM GENIE_SOURCES "${SDK}/src/scheduler/scheduler.cpp")
add_custom_command(OUTPUT "${CMAKE_BINARY_DIR}/long_scheduler.cpp"
    COMMAND "${Python3_EXECUTABLE}" "${CMAKE_SOURCE_DIR}/tools/build/long_scheduler.py" "${SDK}/src/scheduler/scheduler.cpp" "${CMAKE_BINARY_DIR}/long_scheduler.cpp"
    DEPENDS tools/build/long_scheduler.py "${SDK}/src/scheduler/scheduler.cpp" VERBATIM)
add_library(voice_engine STATIC ${GENIE_SOURCES} "${CMAKE_BINARY_DIR}/long_scheduler.cpp" "${CMAKE_BINARY_DIR}/pinyin_table.cpp" "${CMAKE_BINARY_DIR}/v2_engine.cpp" "${CMAKE_BINARY_DIR}/v2_decode.cpp")
target_include_directories(voice_engine PUBLIC "${SDK}/include" PRIVATE "${SDK}/src" "${CMAKE_BINARY_DIR}/include" "${CMAKE_SOURCE_DIR}/.cache/ort/build/native/include")
set(PROJECT_VERSION 0.5.0)
set(PROJECT_VERSION_MAJOR 0)
set(PROJECT_VERSION_MINOR 5)
set(PROJECT_VERSION_PATCH 0)
configure_file("${SDK}/include/genie/version.hpp.in" "include/genie/version.hpp" @ONLY)
target_compile_definitions(voice_engine PRIVATE GENIE_HAVE_ONNXRUNTIME=1 NOMINMAX WIN32_LEAN_AND_MEAN)
target_compile_options(voice_engine PRIVATE /utf-8 /bigobj /MP4)
set(ORT "${CMAKE_SOURCE_DIR}/.cache/ort/runtimes/win-x64/native")
add_library(sonic STATIC ".cache/sonic/sonic.c")
target_include_directories(sonic PUBLIC ".cache/sonic")
# Development-only export of the same tempo implementation for paired audio measurements.
add_library(TempoProbe SHARED EXCLUDE_FROM_ALL ".cache/sonic/sonic.c")
set_target_properties(TempoProbe PROPERTIES WINDOWS_EXPORT_ALL_SYMBOLS ON)
add_library(EasyManboCore SHARED src/core.cpp src/playback.cpp src/speech.cpp src/recording.cpp src/service.cpp src/intel.cpp)
target_compile_options(EasyManboCore PRIVATE /utf-8 /W4 /bigobj)
target_compile_definitions(EasyManboCore PRIVATE EM_CORE_BUILD UNICODE _UNICODE NOMINMAX WIN32_LEAN_AND_MEAN _WIN32_WINNT=0x0A00)
if(EASYMANBO_EXPERIMENTS)
    target_compile_definitions(voice_engine PRIVATE EM_EXPERIMENTS)
    target_compile_definitions(EasyManboCore PRIVATE EM_EXPERIMENTS)
endif()
target_include_directories(EasyManboCore SYSTEM PRIVATE "${SDK}/src" "${SDK}/include" "${CMAKE_SOURCE_DIR}/.cache/http" "${OPENVINO_ROOT}/include")
target_link_directories(EasyManboCore PRIVATE "${SDK}/lib" "${ORT}" "${OPENVINO_ROOT}/libs")
target_link_libraries(EasyManboCore PRIVATE sonic voice_engine onnxruntime openvino ws2_32 winmm ole32 advapi32 bcrypt)

add_executable(EasyManbo WIN32 src/main.cpp src/studio.cpp src/window.rc src/EasyManbo.manifest)
target_compile_options(EasyManbo PRIVATE $<$<COMPILE_LANGUAGE:CXX>:/utf-8> $<$<COMPILE_LANGUAGE:CXX>:/W4>)
target_compile_definitions(EasyManbo PRIVATE UNICODE _UNICODE NOMINMAX WIN32_LEAN_AND_MEAN _WIN32_WINNT=0x0A00)
target_link_libraries(EasyManbo PRIVATE EasyManboCore uxtheme ole32 comdlg32 comctl32 shell32)
set_target_properties(EasyManbo PROPERTIES VS_DPI_AWARE "PerMonitor")



add_executable(FreezeVoice EXCLUDE_FROM_ALL tools/conversion/freeze.cpp)
target_compile_options(FreezeVoice PRIVATE /utf-8 /W4)
target_link_directories(FreezeVoice PRIVATE "${ORT}")
target_link_libraries(FreezeVoice PRIVATE voice_engine onnxruntime)
add_custom_command(TARGET FreezeVoice POST_BUILD COMMAND "${CMAKE_COMMAND}" -E copy_if_different "${ORT}/onnxruntime.dll" "$<TARGET_FILE_DIR:FreezeVoice>")
add_executable(StageGate EXCLUDE_FROM_ALL tests/hardware/stage_gate.cpp src/intel.cpp)
target_compile_options(StageGate PRIVATE /utf-8 /W4)
target_compile_definitions(StageGate PRIVATE NOMINMAX WIN32_LEAN_AND_MEAN)
target_include_directories(StageGate PRIVATE src "${OPENVINO_ROOT}/include")
target_link_directories(StageGate PRIVATE "${ORT}" "${OPENVINO_ROOT}/libs")
target_link_libraries(StageGate PRIVATE voice_engine onnxruntime openvino)

add_executable(CheckRecording EXCLUDE_FROM_ALL tests/native/check_recording.cpp src/recording.cpp)
target_compile_options(CheckRecording PRIVATE /utf-8 /W4)
target_compile_definitions(CheckRecording PRIVATE NOMINMAX WIN32_LEAN_AND_MEAN)
target_include_directories(CheckRecording PRIVATE src)
target_link_libraries(CheckRecording PRIVATE ole32)

add_executable(CheckScheduler EXCLUDE_FROM_ALL tests/native/check_scheduler.cpp)
target_compile_options(CheckScheduler PRIVATE /utf-8 /W4)
target_link_libraries(CheckScheduler PRIVATE voice_engine psapi)
