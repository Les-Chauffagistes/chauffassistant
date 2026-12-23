export type House = {id:string;name:string}
export type Room = {id:string;name:string;house_id:string}
export type Assignment = {id:string;kind:string;room_id:string}
export type Installation = {houses:House[];rooms:Room[];assignments:Assignment[]}
export type Equipment = {type?:string;power?:number|null;energy?:number|null;switchable?:boolean;relay_state?:string;driver?:string;capabilities?:{set_heat_mode?:boolean;heat_levels?:{id:string;name:string;estimated_watts:number}[]};id:string;name:string;online?:boolean;state?:string;model?:string;temperature?:number|null;humidity?:number|null;status?:{operating_state?:string;performance_mode?:string;heat_mode?:string;power_available:boolean;power_estimated:boolean;power_watts:number;hashrate_available:boolean;hashrate_ths:number;temperature_available:boolean;temperature:number}}
