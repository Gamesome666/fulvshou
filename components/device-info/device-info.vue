<script setup>

</script>

<template>
	<view class="device-info-view">
		<button class="device-name btn" hover-class="btn-active">
			设备名
		</button>
		<view class="device-info">
			<view class="device-power">
				电量
			</view>
			<view class="device-status">
				设备状态
			</view>
		</view>
		<button class="phone-call btn" hover-class="btn-active">
			电话
		</button>
		<button class="del-btn btn" hover-class="del-btn-active">
			删除设备
		</button>
	</view>
</template>

<style lang="scss" scoped>
@import "../../common/style/base-variable.scss";
.device-info-view {
	
	.btn {
		background-color: $theme-color-light;
		border-radius: 20rpx;
		padding: 10rpx;
	}
	
	.device-info {
		height: 480rpx;
		display: flex;
		
		view {
			flex-grow: 1;
			margin: 20rpx;
		}
		
		.device-power {
			background-color: blue;
		}
		
		.device-status {
			background-color: red;
		}
	}
	
	.del-btn {
		margin-top: 30rpx;
		background-color: #F6D6D6;
	}
	
	.btn-active {
		background-color: darken($theme-color-light, 10%);
	}
	
	.del-btn-active {
		background-color: darken(#F6D6D6, 10%);
	}
}
</style>