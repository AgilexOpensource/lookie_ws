#! /bin/bash
log_time=[`date '+%Y-%m-%d %H:%M:%S'`]
export home=`cat /etc/passwd | awk -F: '{if($3==1000){print $6}}'`
export user=`cat /etc/passwd | awk -F: '{if($3==1000){print $1}}'`

if [ -z "`ros2 pkg prefix data_tools 2> /dev/null`" ]; then
    if [ -f "$home/ros2_ws/install/setup.bash" ]; then
        echo "$home/ros2_ws/install/setup.bash"
        source $home/ros2_ws/install/setup.bash
    fi
fi

data_tools_path=`ros2 pkg prefix data_tools`

### service
service_cmd=""
if [ ! -f "/lib/systemd/system/record_data.service" ]; then
    service_cmd+="sudo cp $data_tools_path/share/data_tools/service/record_data.service /lib/systemd/system/; "
fi
if [[ `systemctl is-enabled sshd.service` != "enable" ]]; then
    service_cmd+="sudo systemctl enable record_data.service; "
fi
#if [ ! -z "$service_cmd" ]; then
#    echo $service_cmd
    #if ! pkexec bash -c "$service_cmd" >& /dev/null; then
    #    stty echo && echo "can't install service"
    #fi
#fi

### creat link
function make_link()
{
    # 参数2(链接) -> 参数1(路径)
    [ -f "$1" ] && [[ "$1" != "`readlink $2`" ]] && ln -sf "$1" "$2" && echo "link $2 -> $1"
}

make_link $data_tools_path/lib/data_tools/shell/extend_launch.sh $home/extend_launch.sh
make_link $data_tools_path/lib/data_tools/shell/auto_launch.sh $home/auto_launch.sh

### set up can
can_log=`bash $home/ros2_ws/src/Piper_ros/can_config.sh 2>&1`
echo -e  "$log_time\n $can_log\n" >> $home/.can.log
