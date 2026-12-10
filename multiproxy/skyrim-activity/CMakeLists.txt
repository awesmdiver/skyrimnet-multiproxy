# SkyrimNet MultiProxy Activity: the optional second plugin of the Skyrim mod. See README.md here.
cmake_minimum_required(VERSION 3.24)
project(SkyrimNetMultiProxyActivity VERSION 1.0.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

if(NOT DEFINED ENV{COMMONLIB_SSE_FOLDER})
    message(FATAL_ERROR "Set COMMONLIB_SSE_FOLDER to a CommonLibSSE-NG checkout (alandtse/CommonLibVR, branch ng, MIT).")
endif()
# The licence goes out with the DLL, so a checkout under other terms stops the build.
file(READ "$ENV{COMMONLIB_SSE_FOLDER}/LICENSE" commonlib_license)
if(NOT commonlib_license MATCHES "^MIT License")
    message(FATAL_ERROR "This CommonLibSSE-NG checkout is not MIT licensed.")
endif()
set(BUILD_TESTS OFF CACHE BOOL "" FORCE)
set(ENABLE_SKYRIM_SE ON CACHE BOOL "" FORCE)
set(ENABLE_SKYRIM_AE ON CACHE BOOL "" FORCE)
set(ENABLE_SKYRIM_VR ON CACHE BOOL "" FORCE)
add_subdirectory("$ENV{COMMONLIB_SSE_FOLDER}" CommonLibSSE EXCLUDE_FROM_ALL)
include("$ENV{COMMONLIB_SSE_FOLDER}/cmake/CommonLibSSE.cmake")

add_commonlibsse_plugin(${PROJECT_NAME}
    NAME "SkyrimNet MultiProxy Activity"
    AUTHOR "awesmdiver"
    SOURCES src/main.cpp src/sender.cpp)

target_compile_options(${PROJECT_NAME} PRIVATE /W4 /utf-8 /permissive-)
target_include_directories(${PROJECT_NAME} PRIVATE src)
target_link_libraries(${PROJECT_NAME} PRIVATE winhttp)
target_precompile_headers(${PROJECT_NAME} PRIVATE src/PCH.h)          # (the library's generated plugin file needs it too)
# sender.cpp is plain Windows code and must not see the game library's headers.
set_source_files_properties(src/sender.cpp PROPERTIES SKIP_PRECOMPILE_HEADERS ON)
