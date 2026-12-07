#! /bin/bash
export home=`cat /etc/passwd | awk -F: '{if($3==1000){print $6}}'`
export user=`cat /etc/passwd | awk -F: '{if($3==1000){print $1}}'`

if [ -z "`ros2 pkg prefix data_tools 2> /dev/null`" ]; then
    if [ -f "$home/ros2_ws/install/setup.bash" ]; then
        echo "source $home/ros2_ws/install/setup.bash"
        source $home/ros2_ws/install/setup.bash
    fi
fi

# data_tools_path=`ros2 pkg prefix data_tools`

# bash $data_tools_path/lib/data_tools/shell/setup_record.sh

ros2 run data_tools launch_control.py

