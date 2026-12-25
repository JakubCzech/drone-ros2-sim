FROM ros:lyrical-ros-base
ENV MUJOCO_GL=egl LIBGL_ALWAYS_SOFTWARE=1 OPENBLAS_NUM_THREADS=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3-pil python3-venv libegl-mesa0 libgl1 libglfw3 \
    && rm -rf /var/lib/apt/lists/*
RUN python3 -m venv --system-site-packages /opt/lab && \
    /opt/lab/bin/pip install --no-cache-dir --only-binary=:all: mujoco==3.8.1
ENV PATH="/opt/lab/bin:${PATH}"
RUN python -c "import mujoco as m; model=m.MjModel.from_xml_string('<mujoco/>'); m.Renderer(model).close()"
RUN pip install --no-cache-dir --only-binary=:all: opencv-python-headless==4.13.0.92 pymavlink==2.4.50
RUN curl -fsSL --retry 3 https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/object_detection_yolox/object_detection_yolox_2022nov.onnx -o /opt/yolox.onnx && \
    echo "c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063  /opt/yolox.onnx" | sha256sum -c -
RUN --mount=type=bind,target=/src mkdir -p /lab/src/drone_lab && cp -R /src/. /lab/src/drone_lab/ && \
    cd /lab && . /opt/ros/lyrical/setup.sh && python /usr/bin/colcon build --packages-select drone_lab
ENTRYPOINT ["/bin/bash", "/lab/src/drone_lab/entrypoint.sh"]
