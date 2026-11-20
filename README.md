# babaolu

Building high-performance graphics engines, real-time spatial computing platforms, and adaptive AI systems.

I am a software engineer focused on building low-level graphics engines, distributed spatial compute platforms, and real-time synchronized applications. My recent work includes [MobileCAD](https://github.com/babaolu/MobileCAD), a native C++20/Vulkan CAD engine engineered and compiled entirely on-device inside Termux, and [3ill](https://github.com/babaolu/3ill), a multi-phone 3D scene reconstruction platform created for the Meta Global AI Developer Hackathon. I also develop AI-driven learning systems like [learn-assist](https://github.com/babaolu/learn-assist) and real-time synchronized e-commerce services like [clirt](https://github.com/babaolu/clirt).

## Core Focus Areas

**High-Performance Graphics & Mobile Systems**
* Developed [MobileCAD](https://github.com/babaolu/MobileCAD) in C++20 and Vulkan 1.4, interfacing directly with Android's `NativeActivity` and `ANativeWindow` for on-device execution within Termux.
* Implemented Cook-Torrance GGX PBR specular shading, parametric CSG boolean operations, STL/OBJ mesh processing, and architectural BIM features.
* Configured a self-hosting toolchain for ARM64 native binaries, including compilation, packaging, signing, and running directly on mobile hardware.

**Real-Time 3D Reconstruction & Distributed Computing**
* Engineered [3ill](https://github.com/babaolu/3ill) to aggregate multi-device photo and camera pose streams into unified, navigable 3D spatial reconstructions.
* Architected a distributed split-compute pipeline offloading feature extraction, SAM masking, and dense CUDA-COLMAP reconstructions across edge devices and cloud GPU nodes.
* Implemented live placement coverage guidance that dynamically calculates scene blind spots and re-plans positioning during camera drift.

**AI Systems & Adaptive Learning**
* Created [learn-assist](https://github.com/babaolu/learn-assist) to evaluate technical textbook mastery through an automated, multi-stage adaptive tutoring and retention evaluation system.
* Combined local OCR microservices with vision models to clean mangled mathematical notation and complex formulas from scanned textbook PDFs.
* Built isolated item-bank generators with non-author difficulty screening, concept topic mapping, and offline runner isolation.

**Real-Time Full-Stack & Cross-Platform Synchronization**
* Developed [clirt](https://github.com/babaolu/clirt) and [clirt-mobile](https://github.com/babaolu/clirt-mobile), establishing sub-second state and cart synchronization across Svelte web clients and Expo Android apps using Pusher Channels.
* Designed interactive SVG customization engines featuring drag-and-drop vector manipulation, font effects, matrix positioning, and localized pay-on-delivery checkout flows.

**Automated Profile Generation & CI/CD**
* Developed the `babaolu` repository's self-updating mechanism, leveraging GitHub Actions and the Google Gemini API to dynamically generate and maintain this profile README.
* Implemented robust API integration with retry, fallback, and error-handling routines to synthesize real-time commit telemetry and repository metadata into structured documentation.

## Selected Projects

### [babaolu](https://github.com/babaolu/babaolu)
An automated profile generator and CI/CD workflow that dynamically maintains this GitHub profile README based on real-time commit telemetry and repository metadata. Driven by Python scripts running inside GitHub Actions, the system integrates Google's `gemini-3.5-flash` API with robust retry, fallback, and error-handling routines to synthesize low-level development activity and repository releases into structured technical profile documentation.
Stack: Python, GitHub Actions, Google Gemini API

### [MobileCAD](https://github.com/babaolu/MobileCAD)
MobileCAD is a high-performance, native Android 3D CAD application built from the ground up in C++20 and Vulkan 1.1–1.4, featuring Cook-Torrance GGX PBR specular shading. It bypasses traditional Android abstractions by interfacing directly with `NativeActivity` and `ANativeWindow`, enabling a self-hosting toolchain that compiles, packages, and runs ARM64 native binaries entirely on-device within Termux. Recent features include interactive in-app tutorials, STL/OBJ mesh import, S-Pen sketching, parametric CSG operations, zero-lag undo/redo, 3D calipers, and automated GitHub Actions for APK releases with BIM and DXF/STEP support.
Stack: C++, Vulkan, CMake, Shell, Slang, Android NDK, Termux

### [3ill](https://github.com/babaolu/3ill)
Engineered for the Meta Global AI Developer Hackathon, 3ill is a multi-phone 3D scene reconstruction platform. It links multiple mobile devices to aggregate photo and camera pose streams, fusing them into a navigable 3D scene. The system employs a distributed split-compute architecture, offloading tasks like feature extraction, SAM masking, and dense CUDA-COLMAP reconstructions to compute-lender edge devices and cloud GPU nodes. It also provides real-time visual placement guidance, dynamically calculating scene blind spots and re-planning device layouts when cameras drift.
Stack: Python, CUDA, COLMAP, SAM (Segment Anything Model), HTML, Shell

### [learn-assist](https://github.com/babaolu/learn-assist)
learn-assist is an adaptive tutoring system designed to test whether learners can master complex technical topics, such as magnetic resonance imaging signal generation, solely through automated instruction. It resolves corrupted OCR layers in scanned textbook PDFs using vision models and a local OCR microservice, then generates isolated item-banks with dual-model verification, non-author difficulty screening, and concept topic mapping. The system focuses on strict isolation for offline execution and verifies long-term retention.
Stack: Python, Local OCR Microservices, Vision Models

### [clirt-mobile](https://github.com/babaolu/clirt-mobile)
The Android mobile client for the Clirt custom apparel engine, built with TypeScript and Expo/React Native. This application integrates Google OAuth for seamless web session matching, provides interactive vector preview tools for customizing shirt cuts, colors, and typography, and features real-time cart synchronization across devices using Pusher Channels. It includes a localized checkout system supporting all 36 Nigerian states and the FCT, with pay-on-delivery order tracking and self-service account deletion.
Stack: TypeScript, JavaScript, React Native, Expo, Pusher Channels

### [clirt](https://github.com/babaolu/clirt)
A full-stack e-commerce web application for custom T-shirt design in Nigeria, developed with TypeScript and Svelte. The platform features an in-browser live SVG customization canvas, sub-second cross-device cart synchronization powered by Pusher Channels, and transactional notification pipelines via Mailgun. It provides a structured `/api/v1` REST backend shared directly with the native Android application, supports Google sign-in, and offers self-service account deletion, all deployed on Vercel.
Stack: TypeScript, Svelte, CSS, JavaScript, HTML, Pusher Channels, Mailgun

## Technical Skills

**Languages:** C++, Python, TypeScript, JavaScript, HTML, CSS, Shell, CMake, Slang, Svelte

**Graphics, Vision & Spatial Computing:** Vulkan 1.1–1.4, Cook-Torrance GGX PBR, CUDA, COLMAP, Segment Anything Model (SAM), Android NDK, Termux, CSG Operations, 3D Reconstruction

**AI Systems & Data Engineering:** Vision Models, Local OCR, Google Gemini API, Multi-Agent Verification, Adaptive Learning Pipelines, GitHub Actions CI/CD

**Web & Mobile Frameworks:** Svelte, React Native, Expo, Node.js, REST APIs (`/api/v1`), Pusher Channels, Mailgun, Vercel

## Contact

[Email](mailto:babaolu98@gmail.com) | [LinkedIn](https://www.linkedin.com/in/babatunde-adeoti-1614b2b9/)
